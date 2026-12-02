import csv, json, gzip, random, sys, brotli
random.seed(7)
rows=[r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")) if r["Status"]!="Abolition" and r["Lat"] and r["Long"]]
print("booths:", len(rows))
def noms():
    if random.random()<0.35:
        keys=["bbq","cake","coffee","vego","halal","bacon_and_eggs","free_text"]
        return {k:True for k in random.sample(keys, random.randint(1,3))}
    return None
nm=[noms() for _ in rows]
for dp in (None,6,5):
    feats=[]
    for i,r in enumerate(rows):
        lon,lat=float(r["Long"]),float(r["Lat"])
        if dp is not None: lon,lat=round(lon,dp),round(lat,dp)
        else: lon,lat=r["Long"],r["Lat"]; lon,lat=float(lon),float(lat)
        feats.append({"type":"Feature","geometry":{"type":"Point","coordinates":[lon,lat]},
          "properties":{"id":100000+i,"noms":nm[i],"name":r["PPName"],"premises":r["PremisesName"],"state":r["StateAb"],"ec_id":int(r["PPId"])}})
    b=json.dumps({"type":"FeatureCollection","features":feats},separators=(",",":")).encode()
    print(f"{'as stored' if dp is None else str(dp)+' dp':>10}: raw {len(b)/1024:7.0f} KB  gzip-6 {len(gzip.compress(b,6))/1024:5.0f} KB  brotli-5 {len(brotli.compress(b,quality=5))/1024:5.0f} KB  brotli-11 {len(brotli.compress(b,quality=11))/1024:5.0f} KB")
# precision present in source
dec=[len(r["Lat"].split(".")[1]) if "." in r["Lat"] else 0 for r in rows]
print("source lat decimals: min",min(dec),"max",max(dec))
