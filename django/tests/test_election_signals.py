from demsausage.app.models import Elections


def test_deleting_an_election_works(test_election):
    # A18: the post_delete receiver used to require `created` and raise TypeError.
    test_election.delete()

    assert not Elections.objects.filter(id=test_election.id).exists()
