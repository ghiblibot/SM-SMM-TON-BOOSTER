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

@app.post("/api/admin/categories",dependencies=[Depends(admin_auth)])
async def add_category(payload:dict):
    name=str(payload.get("name","")).strip()
    if not name or len(name)>120: raise HTTPException(400,"Category name must be 1–120 characters")
    async with Session() as s:
        if await s.scalar(select(Category).where(Category.name==name)): raise HTTPException(409,"Category already exists")
        row=Category(name=name,active=True); s.add(row); await s.commit(); await s.refresh(row)
        return {"id":row.id,"name":row.name}

@app.post("/api/admin/services",dependencies=[Depends(admin_auth)])
async def add_service(payload:dict):
    try:
        cid=int(payload.get("category_id")); name=str(payload.get("name","")).strip(); price=Decimal(str(payload.get("price_per_1000")))
        if not name or len(name)>160 or not price.is_finite() or price<0: raise ValueError()
    except (ValueError,TypeError,InvalidOperation):
        raise HTTPException(400,"Send category_id, service name and a valid non-negative price_per_1000")
    async with Session() as s:
        cat=await s.get(Category,cid)
        if not cat: raise HTTPException(404,"Category not found")
        row=Service(category_id=cid,name=name,price_per_1000=price,active=True); s.add(row); await s.commit(); await s.refresh(row)
        return {"id":row.id,"category_id":cid,"name":row.name,"price_per_1000":str(row.price_per_1000)}

@app.patch("/api/admin/categories/{category_id}",dependencies=[Depends(admin_auth)])
async def update_category(category_id:int,payload:dict):
    async with Session() as s:
        row=await s.get(Category,category_id)
        if not row: raise HTTPException(404,"Category not found")
        if "name" in payload:
            name=str(payload["name"]).strip()
            if not name or len(name)>120: raise HTTPException(400,"Invalid category name")
            row.name=name
        if "active" in payload: row.active=bool(payload["active"])
        await s.commit()
        return {"ok":True}

@app.patch("/api/admin/services/{service_id}",dependencies=[Depends(admin_auth)])
async def update_service(service_id:int,payload:dict):
    async with Session() as s:
        row=await s.get(Service,service_id)
        if not row: raise HTTPException(404,"Service not found")
        if "name" in payload:
            name=str(payload["name"]).strip()
            if not name or len(name)>160: raise HTTPException(400,"Invalid service name")
            row.name=name
        if "price_per_1000" in payload:
            try: price=Decimal(str(payload["price_per_1000"]))
            except InvalidOperation: raise HTTPException(400,"Invalid price")
            if not price.is_finite() or price<0: raise HTTPException(400,"Invalid price")
            row.price_per_1000=price
        if "active" in payload: row.active=bool(payload["active"])
        await s.commit()
        return {"ok":True}

@app.get("/",include_in_schema=False)
async def home():
    return FileResponse(Path(__file__).parent/"website"/"index.html")

@app.on_event("shutdown")
async def close_db():
    if engine: await engine.dispose()
