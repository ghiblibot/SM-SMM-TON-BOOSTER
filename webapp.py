import os
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from datetime import datetime, timezone, timedelta
import base64, re, json, urllib.request, asyncio
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
import secrets, logging
log=logging.getLogger('sm-smm-booster-web')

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
        await s.execute(text("""CREATE TABLE IF NOT EXISTS auto_confirmation_history (
            id BIGSERIAL PRIMARY KEY,
            deposit_id BIGINT NOT NULL UNIQUE REFERENCES deposits(id),
            amount NUMERIC(14,2) NOT NULL,
            method VARCHAR(20) NOT NULL,
            sender_phone VARCHAR(30),
            transaction_id VARCHAR(160) NOT NULL UNIQUE,
            confirmed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )"""))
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

BSC_RPC_URL=os.getenv("BSC_RPC_URL","https://bsc-dataseed.binance.org").strip()
USDT_BEP20_CONTRACT="0x55d398326f99059ff775485246999027b3197955"
TRANSFER_TOPIC="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

async def _setting(s,key,default=""):
    row=await s.get(SystemSetting,key)
    return row.value if row and row.value is not None else default

async def _live_usd_bdt():
    def fetch():
        req=urllib.request.Request("https://open.er-api.com/v6/latest/USD",headers={"User-Agent":"SM-Team-Deposit-Gateway/1.0"})
        with urllib.request.urlopen(req,timeout=12) as r: data=json.loads(r.read().decode("utf-8"))
        if data.get("result")!="success": raise RuntimeError("FX provider unavailable")
        rate=Decimal(str(data.get("rates",{}).get("BDT","0")))
        if rate<=0: raise RuntimeError("Invalid FX rate")
        return rate
    try: return await asyncio.to_thread(fetch)
    except Exception as exc: raise HTTPException(503,"লাইভ USD/BDT রেট পাওয়া যাচ্ছে না। পরে আবার চেষ্টা করুন।") from exc

async def _rpc(method,params):
    def call():
        body=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params}).encode()
        req=urllib.request.Request(BSC_RPC_URL,data=body,headers={"Content-Type":"application/json","User-Agent":"SM-Team-Deposit-Gateway/1.0"})
        with urllib.request.urlopen(req,timeout=15) as r: payload=json.loads(r.read().decode("utf-8"))
        if payload.get("error"): raise RuntimeError("BSC RPC error")
        return payload.get("result")
    return await asyncio.to_thread(call)

async def _verify_bep20(tx_hash,wallet,quote_block,quoted_at,expires_at,required_amount):
    if not re.fullmatch(r"0x[a-fA-F0-9]{64}",tx_hash): return None
    try:
        chain=await _rpc("eth_chainId",[])
        if str(chain).lower()!="0x38": return None
        receipt=await _rpc("eth_getTransactionReceipt",[tx_hash])
        if not receipt or receipt.get("status")!="0x1": return None
        latest=await _rpc("eth_blockNumber",[])
        if int(receipt["blockNumber"],16)<=int(quote_block or 0) or int(latest,16)-int(receipt["blockNumber"],16)<12: return None
        block=await _rpc("eth_getBlockByNumber",[receipt["blockNumber"],False])
        if not block or not quoted_at or not expires_at: return None
        mined_at=datetime.fromtimestamp(int(block["timestamp"],16),tz=timezone.utc)
        if mined_at < quoted_at or mined_at > expires_at: return None
        recipient="0x"+wallet.lower().removeprefix("0x").rjust(40,"0")
        received=Decimal("0")
        for item in receipt.get("logs",[]):
            topics=item.get("topics",[])
            if item.get("address","").lower()!=USDT_BEP20_CONTRACT or len(topics)<3 or topics[0].lower()!=TRANSFER_TOPIC: continue
            if "0x"+topics[2][-40:].lower()!=recipient: continue
            received += Decimal(int(item.get("data","0x0"),16))/Decimal(10**18)
        return (received,mined_at) if received>0 else None
    except Exception as exc:
        log.warning("BEP20 check temporarily failed: %s",str(exc)[:160])
        return None

@app.post("/api/checkout/{token}/usdt-quote")
async def usdt_quote(token:str):
    rate=await _live_usd_bdt()
    async with Session() as s:
        ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.token==token).with_for_update())
        if not ck: raise HTTPException(404,"Payment link not found")
        d=await s.get(Deposit,ck.deposit_id)
        if not d or d.status not in ("pending_payment","awaiting_gateway"): raise HTTPException(409,"Deposit request is no longer open")
        wallet=await _setting(s,"usdt_bep20_wallet","")
        if not re.fullmatch(r"0x[a-fA-F0-9]{40}",wallet): raise HTTPException(503,"Admin has not configured a valid BEP20 wallet")
        chain=await _rpc("eth_chainId",[])
        if str(chain).lower()!="0x38": raise HTTPException(503,"BSC mainnet RPC unavailable")
        await s.execute(text("SELECT pg_advisory_xact_lock(8675309)"))
        quote_block=await _rpc("eth_blockNumber",[])
        requested=Decimal(d.amount)
        base_amount=(requested/rate).quantize(Decimal("0.000001"),rounding=ROUND_DOWN)
        if base_amount < Decimal("0.100000"):
            raise HTTPException(400,"USDT-এর সর্বনিম্ন ডিপোজিট 0.10 USDT (10 cents)।")
        now=datetime.now(timezone.utc); expires=now+timedelta(minutes=10)
        active=(await s.scalars(select(DepositCheckout.crypto_usdt_amount).where(DepositCheckout.method=="usdt",DepositCheckout.status.in_(["quoted","pending_review"]),DepositCheckout.crypto_expires_at>now))).all()
        occupied={Decimal(v) for v in active if v is not None}
        amount=base_amount
        for _ in range(10000):
            if amount not in occupied: break
            amount+=Decimal("0.000001")
        else: raise HTTPException(503,"এই মুহূর্তে unique USDT amount তৈরি করা যাচ্ছে না।")
        ck.method="usdt"; ck.crypto_rate=rate; ck.crypto_usdt_amount=amount; ck.crypto_wallet_address=wallet; ck.crypto_requested_bdt=requested; ck.crypto_quote_block=int(quote_block,16); ck.crypto_quoted_at=now; ck.crypto_expires_at=expires; ck.status="quoted"
        await s.commit()
        return {"network":"BEP20","requested_bdt":str(requested),"usd_bdt_rate":str(rate),"usdt_amount":str(amount),"wallet_address":wallet,"expires_at":expires.isoformat(),"valid_for_seconds":600,"warning":"শুধু BNB Smart Chain (BEP20) নেটওয়ার্কে USDT পাঠাবেন।"}

@app.post("/api/checkout/{token}/usdt-submit")
async def usdt_submit(token:str,payload:dict):
    tx=str(payload.get("trx_id","")).strip().lower()
    proof=str(payload.get("proof_image","")).strip()
    if not re.fullmatch(r"0x[a-fA-F0-9]{64}",tx): raise HTTPException(400,"সঠিক BEP20 Transaction Hash দিন।")
    if not proof.startswith("data:image/") or len(proof)>4500000: raise HTTPException(400,"সর্বোচ্চ 3 MB-এর Screenshot দিন।")
    if not any(proof.startswith("data:image/"+kind) for kind in ("png","jpeg","webp")): raise HTTPException(400,"PNG, JPEG বা WEBP screenshot দিন।")
    try: base64.b64decode(proof.split(",",1)[1],validate=True)
    except Exception: raise HTTPException(400,"Screenshot file invalid")
    async with Session() as s:
        ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.token==token).with_for_update())
        if not ck or ck.method!="usdt" or not ck.crypto_rate or not ck.crypto_wallet_address: raise HTTPException(409,"আগে USDT quote তৈরি করুন।")
        d=await s.get(Deposit,ck.deposit_id)
        if not d or d.status not in ("pending_payment","awaiting_gateway"): raise HTTPException(409,"Deposit request is no longer open")
        if await s.scalar(select(DepositCheckout).where(DepositCheckout.trx_id==tx)): raise HTTPException(409,"এই TXID আগে জমা হয়েছে।")
        if not ck.crypto_expires_at or not ck.crypto_quoted_at: raise HTTPException(409,"USDT quote expired. নতুন quote তৈরি করুন।")
        ck.trx_id=tx; ck.crypto_proof_image=proof; ck.status="pending_review"; d.method="usdt"; d.status="pending_review"
        await s.commit()
        admin_ids={int(v) for v in os.getenv("ADMIN_IDS","").split(",") if v.strip().isdigit()}
        bot_token=os.getenv("BOT_TOKEN","").strip()
        if admin_ids and bot_token:
            bot=Bot(bot_token)
            try:
                msg=f"🆕 USDT BEP20 Deposit\\n🧾 Deposit ID: #{d.id}\\n👤 User ID: {d.user_id}\\n💰 Requested: {ck.crypto_requested_bdt} BDT\\n₮ Required: {ck.crypto_usdt_amount} USDT\\n📈 Rate: 1 USD = {ck.crypto_rate} BDT\\n🔗 TXID: {tx}\\n⏳ Blockchain verification pending."
                proof_head=ck.crypto_proof_image.split(",",1)[0]
                extension="png" if "png" in proof_head else ("webp" if "webp" in proof_head else "jpg")
                image_data=base64.b64decode(ck.crypto_proof_image.split(",",1)[1])
                for aid in admin_ids:
                    try: await bot.send_photo(aid,BufferedInputFile(image_data,filename=f"usdt-proof-{d.id}.{extension}"),caption=msg)
                    except Exception:
                        try: await bot.send_message(aid,msg)
                        except Exception: pass
            finally: await bot.session.close()
        return {"ok":True,"message":"TXID ও Screenshot জমা হয়েছে। Blockchain confirmation যাচাই চলছে।","payment_id":d.id}

@app.get("/api/admin/usdt-config",dependencies=[Depends(admin_auth)])
async def get_usdt_config():
    async with Session() as s: return {"wallet_address":await _setting(s,"usdt_bep20_wallet","")}

@app.post("/api/admin/usdt-config")
async def save_usdt_config(payload:dict,auth:bool=Depends(admin_auth)):
    wallet=str(payload.get("wallet_address","")).strip()
    if not re.fullmatch(r"0x[a-fA-F0-9]{40}",wallet): raise HTTPException(400,"Valid BEP20 wallet address required")
    async with Session() as s:
        row=await s.get(SystemSetting,"usdt_bep20_wallet")
        if row is None: s.add(SystemSetting(key="usdt_bep20_wallet",value=wallet))
        else: row.value=wallet
        await s.commit()
    return {"ok":True,"wallet_address":wallet}

async def crypto_deposit_poller(bot):
    while True:
        try:
            async with Session() as s:
                pairs=(await s.execute(select(DepositCheckout,Deposit).join(Deposit,Deposit.id==DepositCheckout.deposit_id).where(DepositCheckout.method=="usdt",DepositCheckout.status=="pending_review",DepositCheckout.trx_id.is_not(None)).limit(40))).all()
                jobs=[(ck.id,d.id,d.user_id,ck.trx_id,ck.crypto_wallet_address,ck.crypto_rate,ck.crypto_requested_bdt,ck.crypto_quote_block,ck.crypto_quoted_at,ck.crypto_expires_at,ck.crypto_usdt_amount) for ck,d in pairs]
            for ckid,did,uid,tx,wallet,rate,requested,quote_block,quoted_at,expires_at,required_amount in jobs:
                if not wallet or not rate or not requested: continue
                verification=await _verify_bep20(tx,wallet,quote_block,quoted_at,expires_at,required_amount)
                if verification is None: continue
                received,mined_at=verification
                notice=None
                async with Session() as s:
                    ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.id==ckid).with_for_update())
                    d=await s.scalar(select(Deposit).where(Deposit.id==did).with_for_update())
                    if not ck or not d or ck.status!="pending_review" or d.status!="pending_review": continue
                    if await s.scalar(select(Deposit.id).where(Deposit.provider_payment_id==tx)): continue
                    received_bdt=(received*Decimal(rate)).quantize(Decimal("0.01"),rounding=ROUND_DOWN)
                    credited=min(Decimal(requested),received_bdt).quantize(Decimal("0.01"),rounding=ROUND_DOWN)
                    if credited<=0: continue
                    user=await s.get(User,uid)
                    if not user: continue
                    before=Decimal(user.balance or 0); user.balance=before+credited
                    d.amount=credited; d.provider_payment_id=tx; d.status="approved"
                    ck.crypto_received_usdt=received; ck.status="approved"
                    await s.execute(text("""INSERT INTO auto_confirmation_history
                        (deposit_id, amount, method, sender_phone, transaction_id, confirmed_at)
                        VALUES (:deposit_id, :amount, :method, NULL, :transaction_id, :confirmed_at)
                        ON CONFLICT DO NOTHING"""), {
                        "deposit_id": d.id, "amount": credited, "method": "usdt",
                        "transaction_id": tx, "confirmed_at": mined_at
                    })
                    referral=None
                    if user.referred_by:
                        parent=await s.get(User,user.referred_by)
                        if parent:
                            reward=(credited*Decimal("0.05")).quantize(Decimal("0.01")); parent.balance=Decimal(parent.balance or 0)+reward; parent.referral_rewards=Decimal(parent.referral_rewards or 0)+reward; referral=(parent.id,reward)
                    await s.commit(); notice=(before,user.balance,credited,received,referral)
                if notice:
                    before,after,credited,received,referral=notice
                    try: await bot.send_message(uid,f"✅ USDT ডিপোজিট সফল!\\n💰 Verified: {received:.8f} USDT\\n📥 যোগ হয়েছে: {credited:.2f} BDT\\n📌 আগের ব্যালেন্স: {before:.2f} BDT\\n📌 বর্তমান ব্যালেন্স: {after:.2f} BDT\\n🔗 TX: {tx}")
                    except Exception: pass
        except Exception as exc: log.warning("USDT verifier loop: %s",str(exc)[:180])
        await asyncio.sleep(25)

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

@app.get("/api/admin/auto-confirmations",dependencies=[Depends(admin_auth)])
async def admin_auto_confirmations():
    if Session is None: raise HTTPException(503,"Database is not configured")
    async with Session() as s:
        rows=(await s.execute(text("""SELECT deposit_id, amount, method, sender_phone, transaction_id, confirmed_at
            FROM auto_confirmation_history
            WHERE confirmed_at >= NOW() - INTERVAL '24 hours'
            ORDER BY confirmed_at DESC"""))).mappings().all()
        total=sum((Decimal(str(x["amount"])) for x in rows), Decimal("0"))
        return {"confirmations":[{
            "order_id":x["deposit_id"], "amount":str(x["amount"]), "method":x["method"],
            "sender_phone":x["sender_phone"], "transaction_id":x["transaction_id"],
            "confirmed_at":x["confirmed_at"].isoformat() if x["confirmed_at"] else None
        } for x in rows], "count":len(rows), "total_amount":str(total), "retention_hours":24}

@app.get("/api/admin/deposits",dependencies=[Depends(admin_auth)])
async def admin_deposits(status_filter:str="all",order_id:int|None=None,amount:str|None=None,limit:int=100):
    if Session is None: raise HTTPException(503,"Database is not configured")
    if status_filter not in ("all","pending","success","rejected"):
        raise HTTPException(400,"Invalid deposit status filter")
    limit=max(1,min(limit,200))
    async with Session() as s:
        stmt=select(Deposit,DepositCheckout,User).outerjoin(DepositCheckout,DepositCheckout.deposit_id==Deposit.id).outerjoin(User,User.id==Deposit.user_id)
        if order_id is not None: stmt=stmt.where(Deposit.id==order_id)
        if status_filter=="pending": stmt=stmt.where(Deposit.status.in_(("pending_review","pending_payment","awaiting_gateway")))
        elif status_filter=="success": stmt=stmt.where(Deposit.status.in_(("approved","success")))
        elif status_filter=="rejected": stmt=stmt.where(Deposit.status=="rejected")
        if amount is not None and amount.strip():
            try: wanted=Decimal(amount.strip())
            except InvalidOperation: raise HTTPException(400,"Invalid amount")
            stmt=stmt.where((Deposit.amount==wanted) | (DepositCheckout.crypto_usdt_amount==wanted))
        stmt=stmt.order_by(Deposit.created_at.desc()).limit(limit)
        rows=(await s.execute(stmt)).all()
        items=[]
        for d,ck,u in rows:
            items.append({
                "order_id":d.id,"user_id":d.user_id,"customer_balance":str(u.balance) if u else None,
                "amount":str(d.amount),"method":(ck.method if ck and ck.method else d.method),
                "status":d.status,"transaction_id":ck.trx_id if ck else d.provider_payment_id,
                "sender_phone":ck.sender_phone if ck else None,
                "usdt_amount":str(ck.crypto_usdt_amount) if ck and ck.crypto_usdt_amount is not None else None,
                "receipt_available":bool(ck and ck.crypto_proof_image),
                "created_at":d.created_at.isoformat() if d.created_at else None
            })
    return {"deposits":items,"count":len(items)}

@app.get("/api/admin/deposits/{deposit_id}",dependencies=[Depends(admin_auth)])
async def admin_deposit_detail(deposit_id:int):
    if Session is None: raise HTTPException(503,"Database is not configured")
    async with Session() as s:
        d=await s.get(Deposit,deposit_id)
        if not d: raise HTTPException(404,"Deposit not found")
        ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.deposit_id==d.id))
        u=await s.get(User,d.user_id)
        return {
            "order_id":d.id,"user_id":d.user_id,"customer_balance":str(u.balance) if u else None,
            "amount":str(d.amount),"method":(ck.method if ck and ck.method else d.method),
            "status":d.status,"provider_payment_id":d.provider_payment_id,
            "transaction_id":ck.trx_id if ck else d.provider_payment_id,
            "sender_phone":ck.sender_phone if ck else None,"payment_type":ck.payment_type if ck else None,
            "usdt_amount":str(ck.crypto_usdt_amount) if ck and ck.crypto_usdt_amount is not None else None,
            "usdt_rate":str(ck.crypto_rate) if ck and ck.crypto_rate is not None else None,
            "wallet_address":ck.crypto_wallet_address if ck else None,
            "receipt":ck.crypto_proof_image if ck else None,
            "created_at":d.created_at.isoformat() if d.created_at else None,
            "checkout_status":ck.status if ck else None
        }

@app.post("/api/admin/deposits/{deposit_id}/decision",dependencies=[Depends(admin_auth)])
async def admin_deposit_decision(deposit_id:int,payload:dict):
    action=str(payload.get("action","")).lower().strip()
    if action not in ("approve","reject"): raise HTTPException(400,"Action must be approve or reject")
    async with Session() as s:
        d=await s.scalar(select(Deposit).where(Deposit.id==deposit_id).with_for_update())
        if not d: raise HTTPException(404,"Deposit not found")
        if d.status!="pending_review": raise HTTPException(409,"Only pending-review deposits can be processed")
        ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.deposit_id==d.id).with_for_update())
        u=await s.scalar(select(User).where(User.id==d.user_id).with_for_update())
        if not u: raise HTTPException(404,"Customer account not found")
        if action=="approve":
            if ck and ck.trx_id:
                duplicate=await s.scalar(select(Deposit.id).where(Deposit.provider_payment_id==ck.trx_id,Deposit.id!=d.id))
                if duplicate: raise HTTPException(409,"This transaction ID was already credited to another deposit")
            before=Decimal(u.balance or 0)
            credited=Decimal(d.amount).quantize(Decimal("0.01"))
            if credited<=0: raise HTTPException(400,"Invalid deposit amount")
            u.balance=before+credited
            d.status="approved"
            if ck and ck.trx_id and not d.provider_payment_id: d.provider_payment_id=ck.trx_id
            if u.referred_by:
                parent=await s.scalar(select(User).where(User.id==u.referred_by).with_for_update())
                if parent:
                    reward=(credited*Decimal("0.05")).quantize(Decimal("0.01"))
                    parent.balance=Decimal(parent.balance or 0)+reward
                    parent.referral_rewards=Decimal(parent.referral_rewards or 0)+reward
            if ck: ck.status="approved"
            final_balance=u.balance
        else:
            d.status="rejected"
            if ck: ck.status="rejected"
            credited=Decimal("0"); final_balance=Decimal(u.balance or 0)
        await s.commit()
    return {"ok":True,"order_id":deposit_id,"status":d.status,"credited":str(credited),"customer_balance":str(final_balance)}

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
