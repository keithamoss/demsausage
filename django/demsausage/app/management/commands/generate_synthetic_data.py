"""
Fill a freshly migrated database with synthetic elections, booths, stalls and
their history, for agents, tests and load tests (A21, rounds 139-143).

Every name, address, stall and person is made up. Emails use `example.com`
and IPs come from the documentation ranges (192.0.2.0/24, 2001:db8::/32).
The federal-size set places booths at real public booth positions read from a
file; nothing else is taken from it.

Usage:
    python manage.py generate_synthetic_data --small
    python manage.py generate_synthetic_data --positions map_federal_2025.json
    python manage.py generate_synthetic_data --small --seed 2 --json

The committed fixtures are this command's output (see AGENTS.md):
    python manage.py dumpdata app auth.user --indent 1 -o synthetic_small.json
"""

import csv
import json
import random
from datetime import datetime, time, timedelta, timezone

from django.contrib.auth.models import User
from django.contrib.gis.geos import Point, Polygon
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from demsausage.app.enums import (
    MetaPollingPlaceStatus,
    PollingPlaceJurisdiction,
    PollingPlaceNomsChangeReason,
    PollingPlaceState,
    PollingPlaceStatus,
    StallStatus,
    StallSubmitterType,
    StallTipOffSource,
)
from demsausage.app.models import (
    AllowedUsers,
    Elections,
    MetaPollingPlaces,
    PollingPlaceFacilityType,
    PollingPlaceNoms,
    PollingPlaces,
    Stalls,
)
from demsausage.app.sausage.elections import PERTH, STATE_TIME_ZONES
from demsausage.util import get_env

UTC = timezone.utc

# Rough state boxes (lon/lat) for made-up positions, and the election geometry.
STATE_BBOXES = {
    "NSW": (141.0, -37.5, 153.6, -28.2),
    "VIC": (141.0, -39.1, 149.9, -34.0),
    "QLD": (138.0, -29.0, 153.5, -10.7),
    "WA": (112.9, -35.1, 129.0, -13.7),
    "SA": (129.0, -38.0, 141.0, -26.0),
    "TAS": (144.6, -43.6, 148.5, -39.6),
    "ACT": (148.76, -35.92, 149.4, -35.12),
    "NT": (129.0, -26.0, 138.0, -10.9),
}
AUSTRALIA_BBOX = (112.0, -44.0, 154.0, -9.0)
FIRST_POSTCODE = {
    "NSW": 2000,
    "ACT": 2600,
    "VIC": 3000,
    "QLD": 4000,
    "SA": 5000,
    "WA": 6000,
    "TAS": 7000,
    "NT": 800,
}

# Distributions from Federal 2025 (doc 15 §4.4, experiments/booth_stats_federal_2025.csv).
STATE_WEIGHTS = {
    "NSW": 2255,
    "VIC": 1549,
    "QLD": 1145,
    "WA": 687,
    "SA": 586,
    "TAS": 275,
    "ACT": 95,
    "NT": 38,
}
DIVISIONS_PER_STATE = {
    "NSW": 46,
    "VIC": 38,
    "QLD": 30,
    "WA": 16,
    "SA": 10,
    "TAS": 5,
    "ACT": 3,
    "NT": 2,
}
WHEELCHAIR_WEIGHTS = {"Assisted": 3235, "Full": 2911, "None": 478, "Unknown": 120}
CHANCE_OF_SAUSAGE_WEIGHTS = {None: 2176, 0: 2147, 1: 55, 2: 467, 3: 811, 4: 1088}
FACILITY_TYPE_WEIGHTS = {
    None: 797,
    "Public School": 3628,
    "Community Hall": 1040,
    "Other": 482,
    "Church": 415,
    "Private School": 280,
    "Senior Citizens Centre": 51,
    "Pre-School": 36,
    "Child Care Centre": 8,
    "Courthouse": 6,
    "Hospital": 1,
}
# Stalls with food (not a red cross): keys per stall. The CSV's counts include
# the 792 red crosses, which all have one key, so 1494 - 792 = 702 here.
NOMS_KEY_COUNT_WEIGHTS = {1: 702, 2: 915, 3: 580, 4: 386, 5: 150, 6: 77, 7: 22, 8: 4}
# bbq is on 2,698 of those 2,836 stalls: every stall with 2+ keys (2,134) and
# the rest of the one-key ones. The other keys fill the remaining slots in
# proportion to their counts, which add up to exactly those slots.
SHARE_ONE_KEY_IS_BBQ = (2698 - (2836 - 702)) / 702
OTHER_NOMS_KEY_WEIGHTS = {
    "cake": 1542,
    "free_text": 1119,
    "bacon_and_eggs": 670,
    "coffee": 417,
    "vego": 375,
    "run_out": 210,
    "halal": 183,
}
SHARE_WITH_STALL = 3628 / 6744
SHARE_NOTHING = 792 / 3628
SHARE_WITH_APPROVED_SUBMISSION = 2906 / 3628
SHARE_TWO_DIVISIONS = 0.04
# Stall submissions that weren't approved, per booth, so every status is present.
SHARE_PENDING = 0.02
SHARE_DECLINED = 0.075

SYLLABLES_START = "Wattle Banks Kur Mill Glen Bel Yarra Coo Ash Brook Tal Mar Wil Ever Pen Red Oak Bur Lin Hazel".split()
SYLLABLES_END = "brook dale wood ton ville field ridge vale mere gong bah worth leigh hurst combe ford".split()
STREET_SUFFIXES = "St Rd Ave Pde Dr Cres Tce Way".split()
FIRST_NAMES = "Alex Sam Jo Kim Pat Robin Charlie Jess".split()
STALL_GROUPS = [
    "P&C",
    "Scouts",
    "Rotary Club",
    "Netball Club",
    "Year 6 Camp Fund",
    "Surf Life Saving Club",
    "Community Garden",
    "Fire Brigade",
]
DESCRIPTION_SENTENCES = [
    "Sausages, onions and bread from 8am until we sell out.",
    "All money raised goes to new library books.",
    "Gluten free bread available on request.",
    "Look for the blue gazebo near the main gate.",
    "Homemade slices, cupcakes and lemon tarts on the cake table.",
    "Cash and card accepted.",
    "Vegetarian sausages too, cooked on a separate plate.",
    "Coffee cart run by the senior students.",
    "Come and say hello, we're raising funds for the end of year trip.",
    "Sauce, mustard and a smile included.",
]
FREE_TEXT = [
    "Lemonade",
    "Plant stall",
    "Egg and bacon rolls",
    "Fairy floss and popcorn",
    "Second-hand book sale in the library",
    "Sausage rolls and pies, plus hot chocolate for the kids",
]
# Text length percentiles, (share, characters), from booth_stats_federal_2025.csv:
# p10 to p99 and the max as documented; the 0 point is a guess below p10.
DESCRIPTION_LENGTHS = [
    (0, 10),
    (0.1, 27),
    (0.25, 51),
    (0.5, 82),
    (0.75, 125),
    (0.9, 197),
    (0.99, 603),
    (1, 910),
]
FREE_TEXT_LENGTHS = [
    (0, 4),
    (0.1, 11),
    (0.25, 11),
    (0.5, 24),
    (0.75, 48),
    (0.9, 90),
    (0.99, 214),
    (1, 437),
]
ENTRANCE_LENGTHS = [
    (0, 8),
    (0.1, 22),
    (0.25, 35),
    (0.5, 59),
    (0.75, 87),
    (0.9, 112),
    (0.99, 191),
    (1, 300),
]
BOOTH_INFO_LENGTHS = [
    (0, 100),
    (0.1, 119),
    (0.25, 127),
    (0.5, 132),
    (0.75, 138),
    (0.9, 148),
    (0.99, 187),
    (1, 187),
]
STALL_NAME_LENGTHS = [
    (0, 8),
    (0.1, 20),
    (0.25, 26),
    (0.5, 36),
    (0.75, 45),
    (0.9, 55),
    (0.99, 74),
    (1, 117),
]
OPENING_HOURS_LENGTHS = [
    (0, 4),
    (0.1, 7),
    (0.25, 8),
    (0.5, 9),
    (0.75, 13),
    (0.9, 22),
    (0.99, 38),
    (1, 111),
]
SHARE_WITH_ENTRANCE_DESC = 6622 / 6744
SHARE_WITH_BOOTH_INFO = 84 / 6744
ENTRANCE_PHRASES = [
    "Entrance to polling place: Main door.",
    "Ramp available at the side entrance.",
    "Follow the signs from the car park.",
    "Wheelchair access via the rear gate.",
    "Enter through the main hall doors.",
]
BOOTH_INFO_PHRASES = [
    "Hall at the rear of the site.",
    "Polling is in the library.",
    "Use the gate on the side street.",
    "Parking is limited, so walk if you can.",
]
STALL_NAME_SUFFIXES = [
    "Sausage Sizzle",
    "Cake Stall",
    "Fundraiser",
    "BBQ and Bake Sale",
]
TIPOFF_EXPLANATIONS = [
    "I voted here this morning",
    "Walked past on the way to the shops",
    "My neighbour told me",
    "Saw it while handing out how-to-vote cards",
]
OPENING_HOURS = ["8am-2pm", "8am - 1pm", "From 8am", "8:00-12:00", "9am until sold out"]


def _weighted(rng: random.Random, weights: dict):
    """Pick one key from {value: weight}, e.g. _weighted(rng, {"a": 3, "b": 1})."""
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def _text(rng: random.Random, lengths: list, phrases: list[str]) -> str:
    """
    Made-up text whose length follows `lengths` (percentile points), built
    from `phrases` and cut at the word boundary nearest the drawn length (never
    past the documented maximum), e.g. "Lemonade Plant stall".
    """
    share = rng.random()
    for (share1, length1), (share2, length2) in zip(lengths, lengths[1:]):
        if share <= share2:
            target = round(
                length1 + (length2 - length1) * (share - share1) / (share2 - share1)
            )
            break

    text = ""
    while len(text) < target:
        text = f"{text} {rng.choice(phrases)}".strip()

    # Word ends: before each space, and the end of the text. The nearest one
    # keeps the lengths close to the percentiles; ties go to the shorter.
    longest = lengths[-1][1]
    ends = [i for i, ch in enumerate(text) if ch == " "] + [len(text)]
    ends = [i for i in ends if 0 < i <= longest]
    if not ends:
        return text[:target].strip()
    end = min(ends, key=lambda i: (abs(i - target), i))
    return text[:end].rstrip(" ,;:-")


def _date(day: datetime, days_before: int, minutes: int = 0) -> datetime:
    """Return a fixed timestamp `days_before` days before `day`, so runs repeat."""
    return day - timedelta(days=days_before) + timedelta(minutes=minutes)


def read_positions(path: str) -> list[tuple[float, float, str]]:
    """
    Read booth positions from the public map file or an AEC polling places CSV.

    Args:
        path: a GeoJSON FeatureCollection of points with a `state` property (the
            public `/api/0.1/map/` file), or a CSV with `Lat`, `Long` and
            `StateAb` columns (the AEC file in tests/fixtures/elections/).
    Returns:
        A list of (lon, lat, state). Only positions and states are kept.
    """
    positions = []

    if path.endswith(".csv"):
        with open(path, newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                if row["Status"] in ("Current", "Appointment") and row["Lat"]:
                    positions.append(
                        (float(row["Long"]), float(row["Lat"]), row["StateAb"])
                    )
    else:
        with open(path, encoding="utf-8") as f:
            for feature in json.load(f)["features"]:
                lon, lat = feature["geometry"]["coordinates"][:2]
                positions.append((lon, lat, feature["properties"]["state"]))

    return positions


def made_up_positions(
    rng: random.Random, count: int, states: list[str]
) -> list[tuple[float, float, str]]:
    """Return `count` random (lon, lat, state) points inside the states' boxes."""
    weights = {state: STATE_WEIGHTS[state] for state in states}
    positions = []

    for _ in range(count):
        state = _weighted(rng, weights)
        x1, y1, x2, y2 = STATE_BBOXES[state]
        positions.append(
            (round(rng.uniform(x1, x2), 6), round(rng.uniform(y1, y2), 6), state)
        )

    return positions


class Generator:
    """Builds the synthetic rows for one run. All randomness comes from `rng`."""

    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        names = [a + b for a in SYLLABLES_START for b in SYLLABLES_END]
        self.rng.shuffle(names)
        self.division_names = iter(names)
        self.stall_count = 0
        self.ec_id = 10000
        self.booth_names: set[tuple[str, str]] = set()

    def place_name(self) -> str:
        """A made-up suburb or street name, e.g. "Wattlebrook"."""
        return self.rng.choice(SYLLABLES_START) + self.rng.choice(SYLLABLES_END)

    def divisions(self, positions: list[tuple[float, float, str]]) -> list[list[str]]:
        """
        Assign each position a made-up division, splitting each state into
        west-to-east strips; about 4% of booths also get the next division.
        """
        result: list[list[str]] = [[] for _ in positions]
        by_state: dict[str, list[int]] = {}
        for index, (_, _, state) in enumerate(positions):
            by_state.setdefault(state, []).append(index)

        for state, indexes in sorted(by_state.items()):
            if state == PollingPlaceState.Overseas:
                continue

            count = min(DIVISIONS_PER_STATE[state], max(1, len(indexes) // 45))
            # Unique names: 320 combinations cover the 150 federal divisions.
            names = [next(self.division_names) for _ in range(count)]
            indexes.sort(key=lambda i: positions[i][0])
            for rank, index in enumerate(indexes):
                division = rank * count // len(indexes)
                result[index] = [names[division]]
                if count > 1 and self.rng.random() < SHARE_TWO_DIVISIONS:
                    result[index].append(names[(division + 1) % count])

        return result

    def booth(self, election, position, divisions, facility_types) -> PollingPlaces:
        """An unsaved active booth at `position` = (lon, lat, state)."""
        rng = self.rng
        lon, lat, state = position
        suburb = self.place_name()

        # Unique per election: the public lookup finds a booth by name,
        # premises and state, and returns nothing when two match.
        name, number = suburb, 1
        while (election.short_name, name) in self.booth_names:
            number += 1
            name = f"{suburb} {number}"
        self.booth_names.add((election.short_name, name))
        facility = _weighted(rng, FACILITY_TYPE_WEIGHTS)
        street = f"{self.place_name()} {rng.choice(STREET_SUFFIXES)}"
        self.ec_id += 1

        if state == PollingPlaceState.Overseas:
            address = f"{rng.randint(1, 200)} {street}, {suburb}"
        else:
            postcode = FIRST_POSTCODE[state] + rng.randint(0, 899)
            address = f"{rng.randint(1, 200)} {street}, {suburb.upper()} {state} {postcode:04d}"

        return PollingPlaces(
            election=election,
            geom=Point(lon, lat, srid=4326),
            name=name,
            premises=f"{name} {facility or 'Hall'}",
            facility_type=facility_types.get(facility),
            address=address,
            divisions=divisions,
            state=state,
            wheelchair_access=_weighted(rng, WHEELCHAIR_WEIGHTS),
            entrance_desc=(
                _text(
                    rng,
                    ENTRANCE_LENGTHS,
                    ENTRANCE_PHRASES + [f"Entrance to grounds: {street}."],
                )
                if rng.random() < SHARE_WITH_ENTRANCE_DESC
                else ""
            ),
            booth_info=(
                _text(rng, BOOTH_INFO_LENGTHS, BOOTH_INFO_PHRASES)
                if rng.random() < SHARE_WITH_BOOTH_INFO
                else ""
            ),
            status=PollingPlaceStatus.ACTIVE,
            chance_of_sausage=_weighted(rng, CHANCE_OF_SAUSAGE_WEIGHTS),
            extras={
                "CCD": rng.randint(100000000, 899999999),
                "OrdVoteEst": rng.randint(50, 3000),
                "DecVoteEst": rng.randint(0, 100),
                "NoOrdIssuingOff": rng.randint(1, 12),
                "NoOfDecIssuingOff": rng.randint(0, 3),
                "AdvBoothLocation": f"{name} {facility or 'Hall'}".upper(),
            },
            ec_id=self.ec_id,
        )

    def noms(self) -> dict:
        """A noms dict following the Federal 2025 key counts, e.g. {"bbq": True}."""
        rng = self.rng
        if rng.random() < SHARE_NOTHING:
            return {"nothing": True}

        count = _weighted(rng, NOMS_KEY_COUNT_WEIGHTS)
        keys = {"bbq"} if count > 1 or rng.random() < SHARE_ONE_KEY_IS_BBQ else set()
        while len(keys) < count:
            key = _weighted(rng, OTHER_NOMS_KEY_WEIGHTS)
            # "Run out" needs another key (_check_noms_validity), and stalls
            # with 2+ keys always have bbq, so only a lone run_out is skipped.
            if key != "run_out" or count > 1:
                keys.add(key)

        return {
            key: (
                _text(rng, FREE_TEXT_LENGTHS, FREE_TEXT) if key == "free_text" else True
            )
            for key in sorted(keys)
        }

    def reported_at(self, booth, noms: dict) -> datetime:
        """
        When a report about `booth` came in. Run-out and red-cross reports can
        only be made on polling day (StallsViewSet.create), so they get a time
        between 8am and 4pm in the booth's time zone, leaving 2 hours to
        triage before polls close; everything else comes 1-30 days earlier.
        """
        rng = self.rng
        day = booth.election.election_day

        if noms.get("nothing") or noms.get("run_out"):
            local = datetime.combine(
                day.date(),
                time(rng.randint(8, 15), rng.randint(0, 59)),
                # Polling hours are local; Overseas booths fall back to Perth (A26).
                STATE_TIME_ZONES.get(booth.state, PERTH),
            )
            return local.astimezone(UTC)

        return _date(day, rng.randint(1, 30), rng.randint(0, 1439))

    def stall_text(self) -> dict:
        """Optional name, description, opening hours and website for a stall."""
        rng = self.rng
        group = f"{self.place_name()} {rng.choice(STALL_GROUPS)}"
        return {
            "name": (
                _text(rng, STALL_NAME_LENGTHS, [group] + STALL_NAME_SUFFIXES)
                if rng.random() < 0.37
                else ""
            ),
            "description": (
                _text(rng, DESCRIPTION_LENGTHS, DESCRIPTION_SENTENCES)
                if rng.random() < 0.38
                else ""
            ),
            "opening_hours": (
                _text(rng, OPENING_HOURS_LENGTHS, OPENING_HOURS)
                if rng.random() < 0.37
                else ""
            ),
            "website": (
                f"https://{group.lower().replace(' ', '-').replace('&', 'and')}.example.com"
                if rng.random() < 0.14
                else ""
            ),
        }

    def stall(self, booth, status, noms, text) -> tuple[Stalls, str]:
        """An unsaved stall submission for `booth`, and the submitter's fake IP."""
        rng = self.rng
        self.stall_count += 1

        if noms.get("nothing"):
            submitter_type = StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME
        elif noms.get("run_out"):
            submitter_type = StallSubmitterType.TIPOFF_RUN_OUT
        elif text["name"]:
            submitter_type = StallSubmitterType.OWNER
        else:
            submitter_type = StallSubmitterType.TIPOFF
        is_owner = submitter_type == StallSubmitterType.OWNER

        # As the real forms save them: owners must give a name and description
        # (StallsOwnerSubmissionSerializer); tip-offs have no text fields
        # (StallsTipOffSubmissionSerializer), so they're left blank.
        if is_owner:
            owner_text = {
                **text,
                "description": text["description"]
                or _text(rng, DESCRIPTION_LENGTHS, DESCRIPTION_SENTENCES),
            }
        else:
            owner_text = dict.fromkeys(text, "")

        # The run-out and red-cross forms only offer "Other", with a required
        # explanation (public-redesign stallForm.ts).
        if is_owner:
            tipoff_source = ""
        elif submitter_type == StallSubmitterType.TIPOFF:
            tipoff_source = rng.choice([s.value for s in StallTipOffSource])
        else:
            tipoff_source = StallTipOffSource.Other.value

        stall = Stalls(
            election=booth.election,
            polling_place=booth,
            **owner_text,
            noms=noms,
            email=f"{rng.choice(FIRST_NAMES).lower()}.{self.stall_count}@example.com",
            status=status,
            submitter_type=submitter_type,
            tipoff_source=tipoff_source,
            tipoff_source_other=(
                rng.choice(TIPOFF_EXPLANATIONS)
                if tipoff_source == StallTipOffSource.Other
                else ""
            ),
        )
        # Kept aside: bulk_create overwrites auto_now_add fields on the instance.
        stall.reported = self.reported_at(booth, noms)
        stall.reported_timestamp = stall.reported

        if rng.random() < 0.5:
            ip = f"192.0.2.{rng.randint(1, 254)}"
        else:
            ip = f"2001:db8::{rng.randint(1, 0xFFFF):x}"
        return stall, ip


def _history(model, obj, when, history_type, user=None, **extra):
    """An unsaved django-simple-history row for `obj` as it is now."""
    values = {f.attname: getattr(obj, f.attname) for f in model._meta.fields}
    values.update(extra)
    return model.history.model(
        **values, history_date=when, history_type=history_type, history_user=user
    )


ELECTIONS_SMALL = [
    {
        "name": "Synthetic NSW Election 2027",
        "short_name": "synthetic_nsw_2027",
        "jurisdiction": PollingPlaceJurisdiction.NSW,
        "is_state": True,
        "is_primary": True,
        "election_day": datetime(2027, 3, 27, tzinfo=UTC),
        "booths": 300,
        "states": ["NSW"],
    },
    {
        "name": "Synthetic Federal Election 2025",
        "short_name": "synthetic_federal_2025",
        "jurisdiction": PollingPlaceJurisdiction.AUS,
        "is_federal": True,
        "election_day": datetime(2025, 5, 3, tzinfo=UTC),
        "booths": 120,
        "states": list(STATE_BBOXES),
    },
    {
        "name": "Synthetic Hidden Election 2027",
        "short_name": "synthetic_hidden_2027",
        "jurisdiction": PollingPlaceJurisdiction.VIC,
        "is_state": True,
        "is_hidden": True,
        "election_day": datetime(2027, 11, 27, tzinfo=UTC),
        "booths": 20,
        "states": ["VIC"],
    },
]

ELECTION_FEDERAL = {
    "name": "Synthetic Federal Election 2028",
    "short_name": "synthetic_federal_2028",
    "jurisdiction": PollingPlaceJurisdiction.AUS,
    "is_federal": True,
    "is_primary": True,
    "election_day": datetime(2028, 5, 20, tzinfo=UTC),
}


class Command(BaseCommand):
    help = "Fill a freshly migrated database with seeded synthetic data (A21)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--small",
            action="store_true",
            help="A few hundred booths at made-up positions, for tests and agents.",
        )
        parser.add_argument(
            "--positions",
            help="Map file (GeoJSON) or AEC CSV with booth positions; needed without --small.",
        )
        parser.add_argument("--seed", type=int, default=1)
        parser.add_argument(
            "--json", action="store_true", help="Print the row counts as JSON."
        )

    def handle(self, *args, **options):
        if get_env("ENVIRONMENT") == "PRODUCTION":
            raise CommandError("Refusing to generate synthetic data in production.")
        if Elections.objects.exists():
            raise CommandError("Run this on a freshly migrated, empty database.")
        if not options["small"] and not options["positions"]:
            raise CommandError("Pass --positions, or --small for made-up positions.")

        generator = Generator(options["seed"])

        if options["small"]:
            plans = [
                (spec, made_up_positions(generator.rng, spec["booths"], spec["states"]))
                for spec in ELECTIONS_SMALL
            ]
        else:
            plans = [(ELECTION_FEDERAL, read_positions(options["positions"]))]

        with transaction.atomic():
            counts = self.generate(generator, plans)

        if options["json"]:
            self.stdout.write(json.dumps(counts))
        else:
            self.stdout.write(
                ", ".join(f"{count} {name}" for name, count in counts.items())
            )

    def generate(self, generator: Generator, plans: list) -> dict:  # noqa: C901 (one seeded pass, so rows stay in order)
        """
        Create the admin, elections, booths, noms and stalls with their history.

        bulk_create skips the model signals, so nothing is queued or sent.
        Returns the number of rows created, by kind.
        """
        rng = generator.rng
        joined = datetime(2024, 1, 1, tzinfo=UTC)
        admin = User.objects.create(
            username="synthetic-admin",
            email="admin@example.com",
            first_name="Sam Admin",
            is_staff=True,
            is_superuser=True,
            date_joined=joined,
            # Unusable, like set_unusable_password(), but the same every run.
            password="!synthetic",
        )
        admin.profile.profile_image_url = "https://example.com/avatar.png"
        admin.profile.save()
        AllowedUsers.objects.create(email="admin@example.com")

        facility_types = {
            name: PollingPlaceFacilityType.objects.create(name=name)
            for name in FACILITY_TYPE_WEIGHTS
            if name is not None
        }

        booths: list[PollingPlaces] = []
        for spec, positions in plans:
            # Widened to take in every Australian booth (Lord Howe and Norfolk
            # Islands are east of the box); the address search is bounded by it.
            states = spec.get("states", [])
            x1, y1, x2, y2 = (
                STATE_BBOXES[states[0]] if len(states) == 1 else AUSTRALIA_BBOX
            )
            home = [(x, y) for x, y, s in positions if s != PollingPlaceState.Overseas]
            geom = Polygon.from_bbox(
                (
                    min([x1] + [x for x, _ in home]),
                    min([y1] + [y for _, y in home]),
                    max([x2] + [x for x, _ in home]),
                    max([y2] + [y for _, y in home]),
                )
            )
            geom.srid = 4326
            election = Elections.objects.bulk_create(
                [
                    Elections(
                        geom=geom,
                        polling_places_loaded=True,
                        **{
                            k: v
                            for k, v in spec.items()
                            if k not in ("booths", "states")
                        },
                    )
                ]
            )[0]

            divisions = generator.divisions(positions)
            booths.extend(
                generator.booth(election, position, division, facility_types)
                for position, division in zip(positions, divisions)
            )

        # One meta polling place per booth, as the loader would create.
        mpps = MetaPollingPlaces.objects.bulk_create(
            MetaPollingPlaces(
                status=MetaPollingPlaceStatus.ACTIVE,
                name=b.name,
                premises=b.premises,
                address_1=b.address,
                jurisdiction=(
                    b.state if b.state != PollingPlaceState.Overseas else None
                ),
                overseas=b.state == PollingPlaceState.Overseas,
                geom_location=b.geom,
                facility_type=b.facility_type,
                wheelchair_access=b.wheelchair_access,
            )
            for b in booths
        )
        for booth, mpp in zip(booths, mpps):
            booth.meta_polling_place = mpp
            mpp.created_on = mpp.modified_on = _date(booth.election.election_day, 60)
        PollingPlaces.objects.bulk_create(booths)

        # Stalls on booths: published noms, the approved submission behind most
        # of them, and some pending and declined submissions.
        noms_rows, noms_booths, noms_history = [], [], []
        stalls, stall_ips, stall_history = [], [], []
        for booth in booths:
            if rng.random() < SHARE_WITH_STALL:
                noms = generator.noms()
                text = generator.stall_text()
                noms_row = PollingPlaceNoms(
                    noms=noms,
                    favourited=rng.random() < 0.001,
                    source="Owner" if text["name"] else "Tipoff",
                    **text,
                )
                noms_row.reported = generator.reported_at(booth, noms)
                noms_row.change_reason = PollingPlaceNomsChangeReason.ADDED_DIRECTLY
                noms_rows.append(noms_row)
                noms_booths.append(booth)

                if rng.random() < SHARE_WITH_APPROVED_SUBMISSION:
                    stall, ip = generator.stall(booth, StallStatus.APPROVED, noms, text)
                    stall.triaged_by = admin
                    stall.triaged_on = stall.reported + timedelta(hours=2)
                    # Approving the submission is what published the noms.
                    noms_row.reported = stall.triaged_on
                    noms_row.change_reason = (
                        PollingPlaceNomsChangeReason.APPROVED_AUTOMATIC
                    )
                    stalls.append(stall)
                    stall_ips.append(ip)

            for status, share in (
                (StallStatus.PENDING, SHARE_PENDING),
                (StallStatus.DECLINED, SHARE_DECLINED),
            ):
                if rng.random() < share:
                    stall, ip = generator.stall(
                        booth, status, generator.noms(), generator.stall_text()
                    )
                    if status == StallStatus.DECLINED:
                        stall.triaged_by = admin
                        stall.triaged_on = stall.reported + timedelta(hours=2)
                    stalls.append(stall)
                    stall_ips.append(ip)

        for stall in stalls:
            if stall.status != StallStatus.PENDING:
                stall.previous_status = StallStatus.PENDING

        PollingPlaceNoms.objects.bulk_create(noms_rows)
        for booth, noms_row in zip(noms_booths, noms_rows):
            booth.noms = noms_row
        PollingPlaces.objects.bulk_update(noms_booths, ["noms"])
        Stalls.objects.bulk_create(stalls)

        # bulk_create stamps auto_now(_add) fields with the current time; put
        # back the fixed ones so the same seed gives the same data.
        for noms_row in noms_rows:
            noms_row.first_report = noms_row.latest_report = noms_row.reported
        for stall in stalls:
            stall.reported_timestamp = stall.reported
        PollingPlaceNoms.objects.bulk_update(
            noms_rows, ["first_report", "latest_report"]
        )
        Stalls.objects.bulk_update(stalls, ["reported_timestamp"])
        MetaPollingPlaces.objects.bulk_update(mpps, ["created_on", "modified_on"])

        for noms_row in noms_rows:
            noms_history.append(
                _history(
                    PollingPlaceNoms,
                    noms_row,
                    noms_row.first_report,
                    "+",
                    admin,
                    # Booth history and election stats read this, as set by
                    # the admin views and StallsViewSet.approve().
                    history_change_reason=noms_row.change_reason,
                )
            )
        for stall, ip in zip(stalls, stall_ips):
            if stall.status == StallStatus.PENDING:
                stall_history.append(
                    _history(
                        Stalls, stall, stall.reported_timestamp, "+", ip_address=ip
                    )
                )
                continue

            # Submitted as pending, then triaged by the admin.
            stall_history.append(
                _history(
                    Stalls,
                    stall,
                    stall.reported_timestamp,
                    "+",
                    ip_address=ip,
                    status=StallStatus.PENDING,
                    previous_status=None,
                    triaged_by_id=None,
                    triaged_on=None,
                )
            )
            stall_history.append(
                _history(
                    Stalls, stall, stall.triaged_on, "~", admin, ip_address="192.0.2.1"
                )
            )

        PollingPlaceNoms.history.model.objects.bulk_create(noms_history)
        Stalls.history.model.objects.bulk_create(stall_history)

        return {
            "elections": len(plans),
            "booths": len(booths),
            "noms": len(noms_rows),
            "stalls": len(stalls),
            "stall_history": len(stall_history),
        }
