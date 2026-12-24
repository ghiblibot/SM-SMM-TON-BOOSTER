import os
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from datetime import datetime, timezone
import base64, re, json, urllib.request, asyncio
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
import secrets

from main import Category, Service, Deposit, DepositCheckout, PaymentConfig, SystemSetting, User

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
        # Seed manual payment methods from Render environment variables.
        for method, label, env_key in (("bkash","bKash","PAYMENT_BKASH_NUMBER"), ("nagad","Nagad","PAYMENT_NAGAD_NUMBER"), ("upay","উপায়","PAYMENT_UPAY_NUMBER"), ("rocket","Rocket","PAYMENT_ROCKET_NUMBER")):
            number = os.getenv(env_key, "").strip()
            if number:
                row = await s.scalar(select(PaymentConfig).where(PaymentConfig.method == method))
                if row is None:
                    s.add(PaymentConfig(method=method, display_name=label, number=number, account_name="Personal", active=True))
                elif not row.display_name:
                    row.display_name = label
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

@app.get("/checkout/{token}",include_in_schema=False)
async def checkout_page(token:str):
    return FileResponse(Path(__file__).parent/"website"/"checkout.html")

@app.get("/api/checkout/{token}")
async def checkout_info(token:str):
    async with Session() as s:
        ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.token==token))
        if not ck: raise HTTPException(404,"Payment link not found")
        d=await s.get(Deposit,ck.deposit_id)
        if not d: raise HTTPException(404,"Deposit not found")
        configs=(await s.scalars(select(PaymentConfig).where(PaymentConfig.active.is_(True)))).all()
        methods=[{"method":x.method,"name":x.display_name or x.method.title(),"number":x.number,"account_name":x.account_name} for x in configs]
        wallet_row=await s.get(SystemSetting,"usdt_bep20_wallet")
        wallet=wallet_row.value if wallet_row else ""
        if wallet and not any(x["method"]=="usdt" for x in methods): methods.append({"method":"usdt","name":"USDT","number":"","account_name":"BEP20"})
        return {"payment_id":d.id,"amount":str(d.amount),"status":d.status,"method":ck.method,"methods":methods}

@app.post("/api/checkout/{token}/submit")
async def checkout_submit(token:str,payload:dict):
    method=str(payload.get("method","")).lower().strip()
    payment_type=str(payload.get("payment_type","")).lower().strip()
    trx=str(payload.get("trx_id","")).strip().upper()
    phone=str(payload.get("sender_phone","")).strip().replace(" ","").replace("-","")
    if not method or len(method)>20 or not trx or len(trx)>100:
        raise HTTPException(400,"Choose a payment method and enter a valid TrxID")
    if (method=="nagad" and payment_type not in ("send_money","cash_in")) or (method!="nagad" and payment_type!="send_money"):
        raise HTTPException(400,"Select an allowed payment type")
    if not phone or not phone.isdigit() or not 10<=len(phone)<=14:
        raise HTTPException(400,"Enter the sender mobile number")
    async with Session() as s:
        ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.token==token))
        if not ck: raise HTTPException(404,"Payment link not found")
        d=await s.get(Deposit,ck.deposit_id)
        if not d or d.status not in ("pending_payment","awaiting_gateway"):
            raise HTTPException(409,"This deposit request is no longer open")
        config=await s.scalar(select(PaymentConfig).where(PaymentConfig.method==method,PaymentConfig.active.is_(True)))
        if not config: raise HTTPException(400,"This payment method is not available")
        if await s.scalar(select(DepositCheckout).where(DepositCheckout.trx_id==trx)):
            raise HTTPException(409,"This TrxID has already been submitted")
        ck.method=method; ck.payment_type=payment_type; ck.trx_id=trx; ck.sender_phone=phone[:30]; ck.status="pending_review"
        d.method=method; d.status="pending_review"
        await s.commit()
        # Notify every configured Telegram admin immediately after payment proof is saved.
        admin_ids={int(v) for v in os.getenv("ADMIN_IDS","").split(",") if v.strip().isdigit()}
        bot_token=os.getenv("BOT_TOKEN","").strip()
        if admin_ids and bot_token:
            bot=Bot(bot_token)
            try:
                payment_label=config.display_name or method.title()
                payment_type_label={"send_money":"Send Money","cash_in":"Cash In"}.get(payment_type,payment_type)
                notice=(
                    "🆕 নতুন Deposit Payment Request\\n"
                    "⏳ Status: PENDING REVIEW\\n"
                    "━━━━━━━━━━━━━━━━━━\\n"
                    f"🧾 Deposit ID: #{d.id}\\n"
                    f"👤 User ID: {d.user_id}\\n"
                    f"💰 Amount: {Decimal(d.amount):.2f} BDT\\n"
                    f"🏦 Payment Method: {payment_label}\\n"
                    f"📌 Payment Type: {payment_type_label}\\n"
                    f"📱 Sender Number: {phone}\\n"
                    f"🔖 TrxID: {trx}\\n"
                    "━━━━━━━━━━━━━━━━━━\\n"
                    "দয়া করে পেমেন্ট যাচাই করে Approve অথবা Reject করুন।"
                )
                keyboard=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="✅ Approve",callback_data=f"dapprove:{d.id}"),
                    InlineKeyboardButton(text="❌ Reject",callback_data=f"dreject:{d.id}")
                ]])
                for admin_id in admin_ids:
                    try:
                        await bot.send_message(admin_id,notice,reply_markup=keyboard)
                    except Exception:
                        pass
            finally:
                await bot.session.close()
        return {"ok":True,"message":"TrxID submitted. Admin verification is pending.","payment_id":d.id}

@app.get("/api/admin/payment-configs",dependencies=[Depends(admin_auth)])
async def get_payment_configs():
    async with Session() as s:
        rows=(await s.scalars(select(PaymentConfig).order_by(PaymentConfig.method))).all()
        by={x.method:x for x in rows}
        return {"methods":[{"method":x.method,"name":x.display_name or x.method.title(),"number":x.number,"account_name":x.account_name,"active":x.active} for x in rows]}

@app.post("/api/admin/payment-configs")
async def save_payment_config(payload:dict,auth:bool=Depends(admin_auth)):
    method=str(payload.get("method","")).lower().strip(); number=str(payload.get("number","")).strip(); name=str(payload.get("account_name","")).strip(); active=bool(payload.get("active",False))
    if not method or len(method)>20: raise HTTPException(400,"Invalid payment method")
    if active and (not number or len(number)>40): raise HTTPException(400,"Enter a valid receiving number")
    async with Session() as s:
        row=await s.scalar(select(PaymentConfig).where(PaymentConfig.method==method))
        display_name=str(payload.get("name",method.title())).strip()[:40]
        if row is None: row=PaymentConfig(method=method,display_name=display_name,number=number,account_name=name,active=active); s.add(row)
        else: row.display_name=display_name; row.number=number; row.account_name=name; row.active=active
        await s.commit()
        return {"ok":True,"method":method,"active":active}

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
