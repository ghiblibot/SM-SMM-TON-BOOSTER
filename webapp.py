import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
import secrets

from main import Category, Service

app = FastAPI(title="SM SMM BOOSTER")
security = HTTPBasic()
DB=os.getenv("DATABASE_URL","").strip()
if DB.startswith("postgres://"): DB=DB.replace("postgres://","postgresql+asyncpg://",1)
elif DB.startswith("postgresql://"): DB=DB.replace("postgresql://","postgresql+asyncpg://",1)
engine=create_async_engine(DB,pool_pre_ping=True) if DB else None
Session=async_sessionmaker(engine,expire_on_commit=False) if engine else None

def admin_auth(credentials: HTTPBasicCredentials = Depends(security)):
    username=os.getenv("WEB_ADMIN_USER","").strip()
    password=os.getenv("WEB_ADMIN_PASSWORD","")
    if not username or not password:
        raise HTTPException(status_code=503,detail="Website admin credentials are not configured in hosting environment.")
    ok=secrets.compare_digest(credentials.username,username) and secrets.compare_digest(credentials.password,password)
    if not ok: raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid admin login",headers={"WWW-Authenticate":"Basic"})
    return True

@app.on_event("startup")
async def seed_cpm():
    if Session is None: return
    async with Session() as s:
        cat=await s.scalar(select(Category).where(Category.name=="CPM"))
        if cat is None:
            cat=Category(name="CPM",active=True); s.add(cat); await s.flush()
        svc=await s.scalar(select(Service).where(Service.category_id==cat.id,Service.name=="CPM Campaign"))
        if svc is None:
            s.add(Service(category_id=cat.id,name="CPM Campaign",price_per_1000=Decimal("0"),active=True))
        await s.commit()

@app.post("/api/cpm/quote")
async def cpm_quote(payload:dict):
    try:
        link=str(payload.get("link","")).strip()
        quantity=int(payload.get("quantity",0))
        reaction=str(payload.get("reaction","")).strip()
        if not (link.startswith("https://t.me/") or link.startswith("http://t.me/") or link.startswith("https://telegram.me/")): raise ValueError()
        if quantity < 200 or quantity > 10000000: raise ValueError()
        if reaction not in ("👍","❤️","🔥","👏","😍","🎉"): raise ValueError()
    except Exception:
        raise HTTPException(400,"Valid public Telegram ad link, quantity (minimum 200), and reaction are required")
    async with Session() as s:
        cat=await s.scalar(select(Category).where(Category.name=="CPM"))
        svc=await s.scalar(select(Service).where(Service.category_id==cat.id,Service.name=="CPM Campaign",Service.active.is_(True))) if cat else None
        if not svc: raise HTTPException(503,"CPM service is not enabled")
        total=(Decimal(quantity)*Decimal(svc.price_per_1000)/Decimal(1000)).quantize(Decimal("0.01"))
        return {"service":"CPM Campaign","quantity":quantity,"reaction":reaction,"price_per_1000":str(svc.price_per_1000),"estimated_total":str(total),"status":"quote_only","message":"Quote only. No order is placed, no balance is charged, and no automated ad clicks/reactions are run."}

@app.get("/health")
async def health():
    return {"status":"ok"}

@app.get("/api/catalog")
async def catalog():
    if Session is None: raise HTTPException(503,"Database is not configured")
    async with Session() as s:
        cats=(await s.scalars(select(Category).where(Category.active.is_(True)).order_by(Category.id))).all()
        result=[]
        for cat in cats:
            services=(await s.scalars(select(Service).where(Service.category_id==cat.id,Service.active.is_(True)).order_by(Service.id))).all()
            result.append({"id":cat.id,"name":cat.name,"services":[{"id":v.id,"name":v.name,"price_per_1000":str(v.price_per_1000)} for v in services]})
    return {"brand":"SM SMM BOOSTER","categories":result}

@app.get("/api/admin/catalog",dependencies=[Depends(admin_auth)])
async def admin_catalog():
    if Session is None: raise HTTPException(503,"Database is not configured")
    async with Session() as s:
        cats=(await s.scalars(select(Category).order_by(Category.id))).all()
        result=[]
        for cat in cats:
            services=(await s.scalars(select(Service).where(Service.category_id==cat.id).order_by(Service.id))).all()
            result.append({"id":cat.id,"name":cat.name,"active":cat.active,"services":[{"id":v.id,"name":v.name,"price_per_1000":str(v.price_per_1000),"active":v.active} for v in services]})
    return {"brand":"SM SMM BOOSTER","categories":result}

@app.get("/api/admin/telegram-accounts",dependencies=[Depends(admin_auth)])
async def list_telegram_accounts():
    if Session is None: raise HTTPException(503,"Database is not configured")
    from main import TelegramAccount
    async with Session() as s:
        rows=(await s.scalars(select(TelegramAccount).order_by(TelegramAccount.id.desc()))).all()
        return {"accounts":[{"id":x.id,"country_code":x.country_code,"phone_number":x.phone_number,"created_at":x.created_at.isoformat() if x.created_at else None} for x in rows]}

@app.post("/api/admin/telegram-accounts",dependencies=[Depends(admin_auth)])
async def add_telegram_account(payload:dict):
    from main import TelegramAccount
    country=str(payload.get("country_code","")).strip()
    phone=str(payload.get("phone_number","")).strip().replace(" ","").replace("-","")
    if not country.startswith("+") or not country[1:].isdigit() or len(country)>8:
        raise HTTPException(400,"Country code must look like +880")
    if not phone.isdigit() or not 6<=len(phone)<=18:
        raise HTTPException(400,"Enter a valid phone number without country code")
    normalized=country+phone
    async with Session() as s:
        if await s.scalar(select(TelegramAccount).where(TelegramAccount.phone_number==normalized)):
            raise HTTPException(409,"This Telegram number is already listed")
        row=TelegramAccount(country_code=country,phone_number=normalized)
        s.add(row); await s.commit(); await s.refresh(row)
        return {"id":row.id,"country_code":row.country_code,"phone_number":row.phone_number}

@app.delete("/api/admin/telegram-accounts/{account_id}",dependencies=[Depends(admin_auth)])
async def delete_telegram_account(account_id:int):
    from main import TelegramAccount
    async with Session() as s:
        row=await s.get(TelegramAccount,account_id)
        if not row: raise HTTPException(404,"Account not found")
        await s.delete(row); await s.commit()
        return {"ok":True}

@app.get("/",include_in_schema=False)
async def home():
    return FileResponse(Path(__file__).parent/"website"/"index.html")

@app.on_event("shutdown")
async def close_db():
    if engine: await engine.dispose()
