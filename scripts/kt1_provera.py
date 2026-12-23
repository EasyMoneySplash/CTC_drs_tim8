"""Local KT1 integration test. Run with Python from the Compose project root."""

import subprocess
import sys
from pathlib import Path

TEST = r"""
from base64 import b64decode
from datetime import date
from io import BytesIO
import json
from secrets import token_urlsafe
from uuid import uuid4
from sqlalchemy.orm import sessionmaker
from ctc_engine import create_app
from ctc_engine.database import get_database
from ctc_engine.models.user import User
from ctc_engine.services.passwords import hash_password

def verify(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def run(app, factory):
    client=app.test_client()
    root="/api/locations"
    def call(method, path, status, token=None, **kwargs):
        headers={"Authorization":"Bearer "+token} if token else {}
        r=client.open(path,method=method,headers=headers,**kwargs)
        verify(r.status_code==status,f"{method} {path}: expected {status}, got {r.status_code}")
        return r.get_json() if r.is_json else r.data
    def account(role):
        uid=uuid4()
        email=f"kt1-{uid.hex}@example.com"
        password=token_urlsafe(16)+"aA8!"
        with factory.begin() as s:
            s.add(User(id=uid,email=email,password_hash=hash_password(password),role=role,
                first_name="Test",last_name="Provera",gender="male",date_of_birth=date(1998,1,1),
                country="Srbija",street="Test",street_number="1"))
        token=call("POST","/api/auth/login",200,json=dict(email=email,password=password))["access_token"]
        me=call("GET","/api/users/me",200,token)
        verify(me["role"]==role and me["id"]==str(uid),"Pogresan identitet")
        return token,str(uid)
    a,owner=account("author")
    b,other=account("author")
    c,_=account("angler")
    call("GET",root,401)
    print("OK 1/6 - Prijava dva autora i ribolovca, zabrana bez prijave")
    data=dict(name="KT1 "+uuid4().hex,latitude=45.2,longitude=19.8,water_type="Reka",
        target_fish=["Som","Saran"],season="Leto",time_of_day="Jutro",duration_minutes=120,
        difficulty="beginner",angler_count=2,equipment="Stap",bait="Kukuruz",technique="Plovak",tags=[])
    call("POST",root,403,c,json=data)
    for key,value in dict(latitude=91,longitude=-181,angler_count=0,duration_minutes=-1,
        name="  ",target_fish=[],difficulty="x",author_id=other).items():
        call("POST",root,400,a,json={**data,key:value})
    print("OK 2/6 - Validacija i zabrana kreiranja za ribolovca")
    png=b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=")
    def photo(payload,raw=png):
        return dict(payload=json.dumps(payload),image=(BytesIO(raw),"test.png"))
    row=call("POST",root,201,a,data=photo(data))
    verify(row["name"]==data["name"] and row["author_id"]==owner,"Pogresan autor")
    path=root+"/"+row["id"]
    verify(any(x["id"]==row["id"] for x in call("GET",root,200,c)["locations"]),"Nema lokacije")
    verify(call("GET",path+"/image",200,b)==png,"Slika nije sacuvana")
    print("OK 3/6 - Kreiranje sa slikom i pregled")
    change={"name":"KT1 izmena"}
    for token in (b,c):
        call("PATCH",path,403,token,json=change)
        call("PATCH",path,403,token,data=photo(change))
        call("DELETE",path,403,token)
    call("PATCH",path,400,a,json={"author_id":other})
    call("PATCH",path,415,a,data=photo(change,b"nije slika"))
    call("PATCH",path,413,a,data=photo(change,b"x"*1048577))
    verify(call("GET",path,200,a)==row,"Nedozvoljena promena")
    print("OK 4/6 - Zabrana tudje izmene i brisanja, odbijanje neispravnih slika")
    call("PATCH",path,200,a,json=change)
    verify(call("GET",path,200,b)["name"]==change["name"],"Izmena nije sacuvana")
    verify(call("GET",path+"/image",200,a)==png,"Slika izgubljena")
    updated=call("PATCH",path,200,a,data=photo(change))
    verify(updated["image_key"]!=row["image_key"],"Slika nije zamenjena")
    call("PATCH",path,200,a,data=dict(payload=json.dumps(change),remove_image="true"),content_type="multipart/form-data")
    call("GET",path+"/image",404,a)
    print("OK 5/6 - Izmena, zamena i uklanjanje slike")
    call("DELETE",path,200,a)
    call("GET",path,404,b)
    for token in (a,b,c):
        call("POST","/api/auth/logout",200,token)
        call("GET",root,401,token)
    print("OK 6/6 - Brisanje, odjava i provera opoziva tokena")

app=create_app()
verify(app.config["CTC_ENVIRONMENT"] in ("development","testing"),"Samo za lokalni razvoj")
with app.app_context():
    db=get_database()
    with db.engine.connect() as connection:
        outer=connection.begin()
        try:
            db.session_factory=sessionmaker(bind=connection,expire_on_commit=False,join_transaction_mode="create_savepoint")
            run(app,db.session_factory)
        finally:
            outer.rollback()
            print("Testna PostgreSQL transakcija je ponistena.")
print("KT1 API: 6/6 OK")
"""
if __name__ == "__main__":
    if (
        not Path("compose.yaml").exists()
        or not Path("engine/ctc_engine/routes/locations.py").exists()
    ):
        sys.exit("Pokreni iz glavnog foldera CTC_drs_tim8.")
    sys.exit(
        subprocess.run(
            ["docker", "compose", "exec", "-T", "engine", "python", "-X", "utf8", "-"],
            input=TEST.encode(),
        ).returncode
    )
