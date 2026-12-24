import asyncio, logging, os
from decimal import Decimal, InvalidOperation
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

logging.basicConfig(level=logging.INFO)
log=logging.getLogger("sm-smm-booster")
TOKEN=os.getenv("BOT_TOKEN","").strip()
ADMINS={int(v) for v in os.getenv("ADMIN_IDS","").split(",") if v.strip().isdigit()}
SUPPORT=os.getenv("SUPPORT_USERNAME","akifahmmed12_2_0").strip().lstrip("@")
DB=os.getenv("DATABASE_URL","").strip()
if DB.startswith("postgres://"): DB=DB.replace("postgres://","postgresql+asyncpg://",1)
elif DB.startswith("postgresql://"): DB=DB.replace("postgresql://","postgresql+asyncpg://",1)
class Base(DeclarativeBase): pass
class User(Base):
 __tablename__="users"
 id:Mapped[int]=mapped_column(BigInteger,primary_key=True)
 balance:Mapped[Decimal]=mapped_column(Numeric(14,2),default=Decimal("0"))
 referred_by:Mapped[int|None]=mapped_column(BigInteger,nullable=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class Category(Base):
 __tablename__="categories"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 name:Mapped[str]=mapped_column(String(120),unique=True)
 active:Mapped[bool]=mapped_column(Boolean,default=True)
class Service(Base):
 __tablename__="services"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 category_id:Mapped[int]=mapped_column(ForeignKey("categories.id",ondelete="CASCADE"))
 name:Mapped[str]=mapped_column(String(160))
 price_per_1000:Mapped[Decimal]=mapped_column(Numeric(14,4))
 active:Mapped[bool]=mapped_column(Boolean,default=True)
class Order(Base):
 __tablename__="orders"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(BigInteger,index=True)
 service_id:Mapped[int]=mapped_column(ForeignKey("services.id"))
 quantity:Mapped[int]=mapped_column(Integer)
 total:Mapped[Decimal]=mapped_column(Numeric(14,2))
 target:Mapped[str]=mapped_column(Text)
 status:Mapped[str]=mapped_column(String(32),default="pending")
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class Deposit(Base):
 __tablename__="deposits"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(BigInteger,index=True)
 amount:Mapped[Decimal]=mapped_column(Numeric(14,2))
 method:Mapped[str]=mapped_column(String(40))
 provider_payment_id:Mapped[str|None]=mapped_column(String(160),unique=True,nullable=True)
 status:Mapped[str]=mapped_column(String(32),default="awaiting_gateway")
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class TelegramAccount(Base):
 __tablename__="telegram_accounts"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 country_code:Mapped[str]=mapped_column(String(8))
 phone_number:Mapped[str]=mapped_column(String(24),unique=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class Steps(StatesGroup):
 qty=State(); target=State(); deposit=State(); category=State(); service=State(); deletecat=State()
engine=None
Session=None
def keyboard(admin=False):
 rows=[[KeyboardButton(text="Service"),KeyboardButton(text="My Account")],[KeyboardButton(text="Deposit"),KeyboardButton(text="Balance")],[KeyboardButton(text="Support"),KeyboardButton(text="Refer")],[KeyboardButton(text="My Order")]]
 if admin: rows.append([KeyboardButton(text="Admin Panel")])
 return ReplyKeyboardMarkup(keyboard=rows,resize_keyboard=True)
def inline(rows):
 return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data=d) for t,d in row] for row in rows])
async def ensure_user(s,tg,ref=None):
 u=await s.get(User,tg.id)
 if u is None:
  parent=ref if ref and ref!=tg.id and await s.get(User,ref) else None
  u=User(id=tg.id,balance=Decimal("0"),referred_by=parent); s.add(u); await s.flush()
 return u
async def start(m:Message):
 p=(m.text or "").split(maxsplit=1); ref=int(p[1]) if len(p)>1 and p[1].isdigit() else None
 async with Session() as s: await ensure_user(s,m.from_user,ref); await s.commit()
 await m.answer("Welcome to SM SMM BOOSTER BOT.\nChoose an option:",reply_markup=keyboard(m.from_user.id in ADMINS))
async def services(m:Message):
 async with Session() as s: cats=(await s.scalars(select(Category).where(Category.active.is_(True)).order_by(Category.id))).all()
 if not cats: return await m.answer("No service categories available yet.")
 await m.answer("Choose a category:",reply_markup=inline([[(c.name,f"cat:{c.id}")] for c in cats]))
async def category(c:CallbackQuery):
 cid=int(c.data.split(":")[1])
 async with Session() as s:
  cat=await s.get(Category,cid); rows=(await s.scalars(select(Service).where(Service.category_id==cid,Service.active.is_(True)).order_by(Service.id))).all()
 if not cat or not cat.active: await c.answer("Unavailable",show_alert=True); return
 if not rows: await c.message.answer("No active services in this category.")
 else: await c.message.answer(f"{cat.name}: choose a service",reply_markup=inline([[(f"{v.name} · {v.price_per_1000}/1000",f"svc:{v.id}")] for v in rows]))
 await c.answer()
async def choose_service(c:CallbackQuery,state:FSMContext):
 sid=int(c.data.split(":")[1])
 async with Session() as s: v=await s.get(Service,sid)
 if not v or not v.active: await c.answer("Service unavailable",show_alert=True); return
 await state.update_data(service_id=sid); await state.set_state(Steps.qty)
 await c.message.answer(f"{v.name}\nPrice per 1,000: {v.price_per_1000}\nSend quantity.")
 await c.answer()
async def quantity(m:Message,state:FSMContext):
 try:
  q=int((m.text or "").strip())
  if not 1<=q<=10000000: raise ValueError()
 except ValueError: return await m.answer("Send a valid quantity.")
 await state.update_data(quantity=q); await state.set_state(Steps.target); await m.answer("Send the public target link.")
async def target(m:Message,state:FSMContext):
 await state.clear()
 await m.answer("Order placement is temporarily disabled. The SMM provider API is not connected, so no order was created and no balance was deducted.",reply_markup=keyboard(m.from_user.id in ADMINS))
async def account(m:Message):
 async with Session() as s: u=await s.get(User,m.from_user.id); u=u or await ensure_user(s,m.from_user); await s.commit()
 await m.answer(f"Account ID: {u.id}\nBalance: {u.balance}")
async def balance(m:Message):
 async with Session() as s: u=await s.get(User,m.from_user.id)
 await m.answer(f"Balance: {u.balance if u else 0}")
async def orders(m:Message):
 async with Session() as s: rows=(await s.scalars(select(Order).where(Order.user_id==m.from_user.id).order_by(Order.id.desc()).limit(10))).all()
 await m.answer("\n".join(f"#{o.id} · {o.quantity} units · {o.total} · {o.status}" for o in rows) or "No orders yet.")
async def deposit_start(m:Message,state:FSMContext):
 await state.set_state(Steps.deposit)
 await m.answer("💳 Add Balance\\n\\nআপনি কত টাকা deposit করতে চান, amount লিখুন।\\n\\n🔻 Minimum Deposit: 10.00 BDT\\n📝 Example: 100\\n\\n↩️ Cancel করতে /cancel লিখুন।")
async def deposit_amount(m:Message,state:FSMContext):
 try:
  raw=(m.text or "").strip()
  a=Decimal(raw)
  if not a.is_finite() or a<10 or a>1000000 or a.as_tuple().exponent < -2: raise InvalidOperation()
 except (InvalidOperation,ValueError):
  return await m.answer("❌ সঠিক Amount লিখুন। Minimum Deposit: 10.00 BDT\\nExample: 100")
 async with Session() as s:
  row=Deposit(user_id=m.from_user.id,amount=a.quantize(Decimal("0.01")),method="gateway_pending",status="awaiting_gateway")
  s.add(row)
  await s.commit()
  await s.refresh(row)
 await state.clear()
 amount_text=f"{a.quantize(Decimal('0.01')):.2f}"
 await m.answer("🧾 Payment Request Created\\n━━━━━━━━━━━━━━━━━━━━\\n🆔 Payment ID: \\n#" + str(row.id) + "\\n\\n💰 Amount: " + amount_text + " BDT\\n\\n⏳ Status: Awaiting payment gateway setup\\n\\nPAY NOW এখনো চালু হয়নি। অনুমোদিত payment gateway সংযুক্ত হলে এই Payment ID দিয়ে checkout চালু হবে। এখনো কোনো টাকা কাটা হয়নি এবং balance-এ কোনো টাকা যোগ হয়নি।",reply_markup=keyboard(m.from_user.id in ADMINS))
async def admin(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 await m.answer("Admin Panel",reply_markup=inline([[("Add Category","adm:addcat"),("List Categories","adm:cats")],[("Add Service","adm:addsvc"),("List Services","adm:svcs")],[("Delete Category","adm:delcat")]]))
async def admin_action(c:CallbackQuery,state:FSMContext):
 if c.from_user.id not in ADMINS: return await c.answer("Unauthorized",show_alert=True)
 a=c.data.split(":")[1]
 if a=="addcat": await state.set_state(Steps.category); await c.message.answer("Send category name.")
 elif a=="addsvc":
  async with Session() as s: cats=(await s.scalars(select(Category).order_by(Category.id))).all()
  if not cats: await c.message.answer("Create a category first.")
  else:
   await state.set_state(Steps.service); await c.message.answer("Send: category_id | service name | price_per_1000\n"+ "\n".join(f"{x.id}: {x.name}" for x in cats))
 elif a=="cats":
  async with Session() as s: xs=(await s.scalars(select(Category).order_by(Category.id))).all()
  await c.message.answer("\n".join(f"{x.id}: {x.name} [{'ON' if x.active else 'OFF'}]" for x in xs) or "No categories.")
 elif a=="svcs":
  async with Session() as s: xs=(await s.execute(select(Service,Category.name).join(Category))).all()
  await c.message.answer("\n".join(f"{v.id}: {cat} / {v.name} / {v.price_per_1000} per 1000" for v,cat in xs) or "No services.")
 elif a=="delcat": await state.set_state(Steps.deletecat); await c.message.answer("Send category ID to delete.")
 await c.answer()
async def add_category(m:Message,state:FSMContext):
 name=(m.text or "").strip()
 if not name or len(name)>120: return await m.answer("Name must be 1–120 characters.")
 async with Session() as s:
  if await s.scalar(select(Category).where(Category.name==name)): return await m.answer("Already exists.")
  s.add(Category(name=name)); await s.commit()
 await state.clear(); await m.answer("Category created.")
async def add_service(m:Message,state:FSMContext):
 try:
  cid_s,name,price_s=[x.strip() for x in m.text.split("|",2)]; cid=int(cid_s); price=Decimal(price_s)
  if not name or len(name)>160 or not price.is_finite() or price<0: raise ValueError()
 except Exception: return await m.answer("Format: category_id | service name | price_per_1000")
 async with Session() as s:
  if not await s.get(Category,cid): return await m.answer("Category not found.")
  s.add(Service(category_id=cid,name=name,price_per_1000=price)); await s.commit()
 await state.clear(); await m.answer("Service created.")
async def delete_category(m:Message,state:FSMContext):
 try: cid=int(m.text.strip())
 except Exception: return await m.answer("Send a numeric category ID.")
 async with Session() as s:
  cat=await s.get(Category,cid)
  if not cat: return await m.answer("Not found.")
  used=await s.scalar(select(func.count()).select_from(Service).where(Service.category_id==cid))
  if used: return await m.answer("This category still has services. Delete or move its services first.")
  await s.delete(cat); await s.commit()
 await state.clear(); await m.answer("Category deleted.")
async def rename_category(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try: cid,name=[x.strip() for x in m.text.split(" ",1)[1].split("|",1)]; cid=int(cid)
 except Exception: return await m.answer("Use /renamecat ID | new name")
 async with Session() as s:
  x=await s.get(Category,cid)
  if not x: return await m.answer("Category not found.")
  x.name=name[:120]; await s.commit()
 await m.answer("Category renamed.")
async def rename_service(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try: sid,name=[x.strip() for x in m.text.split(" ",1)[1].split("|",1)]; sid=int(sid)
 except Exception: return await m.answer("Use /renameservice ID | new name")
 async with Session() as s:
  x=await s.get(Service,sid)
  if not x: return await m.answer("Service not found.")
  x.name=name[:160]; await s.commit()
 await m.answer("Service renamed.")
async def set_price(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try:
  sid_s,p_s=[x.strip() for x in m.text.split(" ",1)[1].split("|",1)]
  sid=int(sid_s); p=Decimal(p_s)
  if not p.is_finite() or p<0: raise ValueError()
 except Exception: return await m.answer("Use /setprice SERVICE_ID | PRICE_PER_1000")
 async with Session() as s:
  x=await s.get(Service,sid)
  if not x: return await m.answer("Service not found.")
  x.price_per_1000=p; await s.commit()
 await m.answer("Price updated (per 1,000 units).")
async def toggle_service(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try: sid=int(m.text.split(maxsplit=1)[1])
 except Exception: return await m.answer("Use /toggleservice SERVICE_ID")
 async with Session() as s:
  x=await s.get(Service,sid)
  if not x: return await m.answer("Service not found.")
  x.active=not x.active; status=x.active; await s.commit()
 await m.answer("Service is now "+("ON" if status else "OFF")+".")
async def delete_service(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try: sid=int(m.text.split(maxsplit=1)[1])
 except Exception: return await m.answer("Use /deleteservice SERVICE_ID")
 async with Session() as s:
  x=await s.get(Service,sid)
  if not x: return await m.answer("Service not found.")
  used=await s.scalar(select(func.count()).select_from(Order).where(Order.service_id==sid))
  if used: return await m.answer("This service has order history and cannot be deleted. Turn it OFF instead.")
  await s.delete(x); await s.commit()
 await m.answer("Service deleted.")
async def support(m:Message):
 if SUPPORT:
  await m.answer(f"🎧 Customer Support\\n━━━━━━━━━━━━━━━━━━━━\\nPayment, order বা account সংক্রান্ত সমস্যায় Support Team-এর সাথে যোগাযোগ করুন।\\n\\n👤 @{SUPPORT}",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Open Support Chat",url=f"https://t.me/{SUPPORT}")]]))
 else:
  await m.answer("Support contact not configured.")
async def refer(m:Message,bot:Bot):
 me=await bot.get_me(); await m.answer(f"Your referral link:\nhttps://t.me/{me.username}?start={m.from_user.id}")
async def cancel(m:Message,state:FSMContext):
 await state.clear(); await m.answer("Cancelled.",reply_markup=keyboard(m.from_user.id in ADMINS))
async def health_server():
 async def handle(reader,writer):
  try:
   request=await asyncio.wait_for(reader.readline(),timeout=5)
   while True:
    line=await asyncio.wait_for(reader.readline(),timeout=5)
    if line in (b"\r\n",b"\n",b""): break
   path=request.decode("latin-1","ignore").split(" ")[1] if request else "/"
   body=b"ok\n" if path in ("/","/health") else b"not found\n"
   status=b"200 OK" if path in ("/","/health") else b"404 Not Found"
   writer.write(b"HTTP/1.1 "+status+b"\r\nContent-Type: text/plain\r\nContent-Length: "+str(len(body)).encode()+b"\r\nConnection: close\r\n\r\n"+body)
   await writer.drain()
  except Exception:
   pass
  finally:
   writer.close()
   try: await writer.wait_closed()
   except Exception: pass
 server=await asyncio.start_server(handle,"0.0.0.0",int(os.getenv("PORT","10000")))
 log.info("Health server listening on port %s",os.getenv("PORT","10000"))
 return server
async def main():
 global engine,Session,TOKEN
 if not DB: raise RuntimeError("DATABASE_URL missing")
 engine=create_async_engine(DB,pool_pre_ping=True)
 Session=async_sessionmaker(engine,expire_on_commit=False)
 async with engine.begin() as c: await c.run_sync(Base.metadata.create_all)
 if not TOKEN:
  log.warning("BOT_TOKEN not set. Waiting for token to be added in Render Environment.")
  while not os.getenv("BOT_TOKEN","").strip(): await asyncio.sleep(30)
  TOKEN=os.getenv("BOT_TOKEN","").strip()
 bot=Bot(TOKEN); dp=Dispatcher()
 dp.message.register(start,CommandStart()); dp.message.register(cancel,Command("cancel"))
 dp.message.register(rename_category,Command("renamecat")); dp.message.register(rename_service,Command("renameservice"))
 dp.message.register(set_price,Command("setprice")); dp.message.register(toggle_service,Command("toggleservice"))
 dp.message.register(delete_service,Command("deleteservice"))
 dp.message.register(services,F.text=="Service"); dp.message.register(account,F.text=="My Account")
 dp.message.register(deposit_start,F.text=="Deposit"); dp.message.register(balance,F.text=="Balance")
 dp.message.register(support,F.text=="Support"); dp.message.register(refer,F.text=="Refer")
 dp.message.register(orders,F.text=="My Order"); dp.message.register(admin,F.text=="Admin Panel")
 dp.callback_query.register(category,F.data.startswith("cat:")); dp.callback_query.register(choose_service,F.data.startswith("svc:"))
 dp.callback_query.register(admin_action,F.data.startswith("adm:"))
 dp.message.register(quantity,Steps.qty); dp.message.register(target,Steps.target); dp.message.register(deposit_amount,Steps.deposit)
 dp.message.register(add_category,Steps.category); dp.message.register(add_service,Steps.service); dp.message.register(delete_category,Steps.deletecat)
 import uvicorn
 from webapp import app as website_app
 config=uvicorn.Config(website_app,host="0.0.0.0",port=int(os.getenv("PORT","10000")),log_level="info")
 server=uvicorn.Server(config)
 web_task=asyncio.create_task(server.serve(),name="website")
 try:
  await dp.start_polling(bot)
 finally:
  server.should_exit=True
  await web_task
  await bot.session.close(); await engine.dispose()
if __name__=="__main__": asyncio.run(main())
