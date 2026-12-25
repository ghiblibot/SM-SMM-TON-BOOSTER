import asyncio, logging, os, secrets, hashlib, re, unicodedata, json, html, urllib.request, urllib.parse, urllib.error
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from urllib.parse import urlparse
from sqlalchemy import text
from aiogram import Bot, Dispatcher, F
from aiogram import BaseMiddleware
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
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
 referral_rewards:Mapped[Decimal]=mapped_column(Numeric(14,2),default=Decimal("0"))
 referred_by:Mapped[int|None]=mapped_column(BigInteger,nullable=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class Category(Base):
 __tablename__="categories"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 name:Mapped[str]=mapped_column(String(120),unique=True)
 kind:Mapped[str]=mapped_column(String(24),default="smm")
 active:Mapped[bool]=mapped_column(Boolean,default=True)
class Service(Base):
 __tablename__="services"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 category_id:Mapped[int]=mapped_column(ForeignKey("categories.id",ondelete="CASCADE"))
 name:Mapped[str]=mapped_column(String(160))
 price_per_1000:Mapped[Decimal]=mapped_column(Numeric(14,4))
 pricing_type:Mapped[str]=mapped_column(String(20),default="per_1000")
 min_quantity:Mapped[int]=mapped_column(Integer,default=100)
 max_quantity:Mapped[int]=mapped_column(Integer,default=100000)
 active:Mapped[bool]=mapped_column(Boolean,default=True)
 provider_service_id:Mapped[str|None]=mapped_column(String(80),nullable=True,index=True)
 provider_type:Mapped[str]=mapped_column(String(80),default="Default")
 provider_server_id:Mapped[int|None]=mapped_column(ForeignKey("provider_servers.id"),nullable=True)
class Order(Base):
 __tablename__="orders"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 user_id:Mapped[int]=mapped_column(BigInteger,index=True)
 service_id:Mapped[int]=mapped_column(ForeignKey("services.id"))
 quantity:Mapped[int]=mapped_column(Integer)
 total:Mapped[Decimal]=mapped_column(Numeric(14,2))
 target:Mapped[str]=mapped_column(Text)
 provider_order_id:Mapped[str|None]=mapped_column(String(80),nullable=True)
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
class PaymentConfig(Base):
 __tablename__="payment_configs"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 method:Mapped[str]=mapped_column(String(20),unique=True)
 display_name:Mapped[str]=mapped_column(String(40),default="")
 number:Mapped[str]=mapped_column(String(40),default="")
 account_name:Mapped[str]=mapped_column(String(120),default="")
 active:Mapped[bool]=mapped_column(Boolean,default=False)
class ProviderServer(Base):
 __tablename__="provider_servers"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 name:Mapped[str]=mapped_column(String(100),unique=True)
 api_url:Mapped[str|None]=mapped_column(Text,nullable=True)
 api_key:Mapped[str|None]=mapped_column(Text,nullable=True)
 active:Mapped[bool]=mapped_column(Boolean,default=False)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class DepositCheckout(Base):
 __tablename__="deposit_checkouts"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 deposit_id:Mapped[int]=mapped_column(ForeignKey("deposits.id",ondelete="CASCADE"),unique=True)
 token:Mapped[str]=mapped_column(String(96),unique=True,index=True)
 method:Mapped[str|None]=mapped_column(String(20),nullable=True)
 payment_type:Mapped[str|None]=mapped_column(String(20),nullable=True)
 trx_id:Mapped[str|None]=mapped_column(String(100),unique=True,nullable=True)
 sender_phone:Mapped[str|None]=mapped_column(String(30),nullable=True)
 crypto_rate:Mapped[Decimal|None]=mapped_column(Numeric(14,6),nullable=True)
 crypto_usdt_amount:Mapped[Decimal|None]=mapped_column(Numeric(24,8),nullable=True)
 crypto_wallet_address:Mapped[str|None]=mapped_column(String(64),nullable=True)
 crypto_quote_block:Mapped[int|None]=mapped_column(BigInteger,nullable=True)
 crypto_quoted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
 crypto_expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
 crypto_requested_bdt:Mapped[Decimal|None]=mapped_column(Numeric(14,2),nullable=True)
 crypto_received_usdt:Mapped[Decimal|None]=mapped_column(Numeric(24,8),nullable=True)
 crypto_proof_image:Mapped[str|None]=mapped_column(Text,nullable=True)
 status:Mapped[str]=mapped_column(String(32),default="choose_method")
class SystemSetting(Base):
 __tablename__="system_settings"
 key:Mapped[str]=mapped_column(String(60),primary_key=True)
 value:Mapped[str]=mapped_column(String(120),nullable=False)
class TelegramAccount(Base):
 __tablename__="telegram_accounts"
 id:Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
 country_code:Mapped[str]=mapped_column(String(8))
 phone_number:Mapped[str]=mapped_column(String(24),unique=True)
 created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
class Steps(StatesGroup):
 qty=State(); target=State(); deposit=State(); category=State(); service=State(); deletecat=State(); min_deposit=State(); payment_method=State(); payment_number=State(); service_name=State(); service_price=State(); edit_service_name=State(); edit_service_price=State(); order_category=State(); order_service=State(); add_server=State(); provider_url=State(); provider_key=State(); provider_markup=State(); provider_extra=State(); referral_percent=State(); broadcast=State(); broadcast_confirm=State()
engine=None
Session=None
async def provider_request(api_url, api_key, params):
 def call():
  body=urllib.parse.urlencode({"key":api_key,**params}).encode()
  req=urllib.request.Request(api_url,data=body,headers={"Content-Type":"application/x-www-form-urlencoded"},method="POST")
  with urllib.request.urlopen(req,timeout=25) as r: raw=r.read().decode("utf-8","replace")
  try: return json.loads(raw)
  except Exception: raise RuntimeError("Provider invalid JSON")
 try: return await asyncio.to_thread(call)
 except urllib.error.HTTPError as e: raise RuntimeError("Provider HTTP "+str(e.code)+": "+e.read().decode("utf-8","replace")[:200])
async def configure_smmrx_from_env():
 api_url=os.getenv("SMMRX_API_URL","https://smmrx.com/api/v2").strip()
 api_key=os.getenv("SMMRX_API_KEY","").strip()
 if not api_key: return False
 async with Session() as s:
  x=await s.scalar(select(ProviderServer).where(ProviderServer.name=="SMMRX"))
  if x is None: s.add(ProviderServer(name="SMMRX",api_url=api_url,api_key=api_key,active=True))
  else: x.api_url=api_url; x.api_key=api_key; x.active=True
  setting=await s.get(SystemSetting,"provider_markup")
  if setting is None: s.add(SystemSetting(key="provider_markup",value="2"))
  else: setting.value="2"
  await s.commit()
 return True
async def get_usd_bdt_rate():
 # Provider website catalog prices are already displayed in BDT.
 # No USD conversion is used for catalog pricing.
 return Decimal("1")
async def configure_smmzom_from_env():
 api_url=os.getenv("SMMZOM_API_URL","https://smmzom.com/api/v2").strip()
 api_key=os.getenv("SMMZOM_API_KEY","").strip()
 if not api_key: return False
 result=await provider_request(api_url,api_key,{"action":"balance"})
 if not isinstance(result,dict) or "balance" not in result:
  raise RuntimeError("Smmzom API balance verification failed")
 async with Session() as s:
  x=await s.scalar(select(ProviderServer).where(ProviderServer.name=="Smmzom"))
  if x is None:
   x=ProviderServer(name="Smmzom",api_url=api_url,api_key=api_key,active=True); s.add(x)
  else:
   x.api_url=api_url; x.api_key=api_key; x.active=True
  setting=await s.get(SystemSetting,"provider_markup")
  if setting is None: s.add(SystemSetting(key="provider_markup",value="2"))
  await s.commit()
 return True
async def sync_provider_catalog(provider_name):
 async with Session() as s:
  server=await s.scalar(select(ProviderServer).where(ProviderServer.name==provider_name,ProviderServer.active.is_(True)))
 if not server or not server.api_url or not server.api_key:
  raise RuntimeError(provider_name+" API is not configured.")
 data=await provider_request(server.api_url,server.api_key,{"action":"services"})
 if not isinstance(data,list):
  raise RuntimeError(str(data.get("error","Invalid service list")) if isinstance(data,dict) else "Invalid service list")
 rows=[]
 for x in data:
  try:
   pid=str(x["service"]); name=str(x["name"]).strip()[:160]
   cat=str(x.get("category") or "Other Services").strip()[:120]
   service_type=str(x.get("type") or "Default").strip()[:80]
   # Free Fire/top-up remains manual and is deliberately excluded from provider sync.
   free_fire_text=(name+" "+cat).lower().replace("_"," ").replace("-"," ")
   if "free fire" in free_fire_text or "freefire" in free_fire_text:
    continue
   rate=Decimal(str(x["rate"])); mn=int(x.get("min",1)); mx=int(x.get("max",10000000))
   if pid and name and rate.is_finite() and rate>=0 and mn>0 and mx>=mn:
    rows.append((pid,name,cat,service_type,rate,mn,mx))
  except Exception: pass
 if not rows: raise RuntimeError(provider_name+": no valid services returned; existing catalog was preserved.")
 # Smmzom catalog rates are handled as BDT per 1,000; do not apply USD/BDT FX.
 # Other providers such as SMMRX retain their USD-to-BDT conversion.
 is_smmzom=provider_name.strip().lower()=="smmzom"
 usd_bdt=Decimal("1") if is_smmzom else await get_usd_bdt_rate()
 async with Session() as s:
  catmap={}
  for pid,name,cat,service_type,rate,mn,mx in rows:
   if cat not in catmap:
    cr=await s.scalar(select(Category).where(Category.name==cat))
    if cr is None:
     cr=Category(name=cat,kind="smm",active=True); s.add(cr); await s.flush()
    cr.active=True; cr.kind="smm"; catmap[cat]=cr
  incoming={x[0] for x in rows}
  old=(await s.scalars(select(Service).where(Service.provider_server_id==server.id))).all()
  for v in old:
   if v.provider_service_id not in incoming: v.active=False
  setting=await s.get(SystemSetting,"provider_markup")
  provider_markup=Decimal(setting.value) if setting and setting.value else Decimal("2")
  for pid,name,cat,service_type,rate,mn,mx in rows:
   v=await s.scalar(select(Service).where(Service.provider_server_id==server.id,Service.provider_service_id==pid))
   # All provider website catalog rates are already BDT.
   # Never convert or multiply by a USD/BDT exchange rate.
   # Apply the user's markup tier directly to the original BDT rate.
   base_rate=rate
   markup=(Decimal("0") if base_rate<Decimal("3") else Decimal("2") if base_rate<=Decimal("20") else Decimal("5") if base_rate<=Decimal("100") else Decimal("10") if base_rate<=Decimal("300") else Decimal("20"))
   package_type=False
   price=(base_rate+markup).quantize(Decimal("0.0001"))
   if v is None:
    v=Service(category_id=catmap[cat].id,name=name,price_per_1000=price,pricing_type="fixed" if package_type else "per_1000",min_quantity=1 if package_type else mn,max_quantity=1 if package_type else mx,active=True,provider_service_id=pid,provider_type=service_type,provider_server_id=server.id)
    s.add(v)
   else:
    v.category_id=catmap[cat].id; v.name=name; v.provider_type=service_type
    v.price_per_1000=price; v.pricing_type="fixed" if package_type else "per_1000"
    v.min_quantity=1 if package_type else mn; v.max_quantity=1 if package_type else mx; v.active=True
  await s.commit()
 return len(rows),len(catmap)
async def sync_smmrx_catalog():
 return await sync_provider_catalog("SMMRX")
async def sync_all_provider_catalogs():
 results=[]
 async with Session() as s:
  servers=(await s.scalars(select(ProviderServer).where(ProviderServer.active.is_(True)).order_by(ProviderServer.id))).all()
  names=[x.name for x in servers if x.api_url and x.api_key]
 for name in names:
  try:
   count,cats=await sync_provider_catalog(name)
   results.append((name,count,cats,None))
   log.info("%s catalog refreshed: %s services in %s categories",name,count,cats)
  except Exception as e:
   results.append((name,0,0,str(e)[:200]))
   log.warning("%s catalog refresh failed: %s",name,str(e)[:200])
 return results
async def provider_catalog_poller():
 while True:
  try:
   await asyncio.sleep(60)
   await sync_all_provider_catalogs()
  except Exception as e: log.warning("Provider catalog refresh loop failed: %s",str(e)[:200])
def clean_emoji(value):
 return str(value).replace("\\n", "\n")
def has_emoji(value):
 return any(ord(ch)>=0x1F000 or 0x2600<=ord(ch)<=0x27BF for ch in str(value))
def ensure_message_emoji(value):
 value=clean_emoji(value)
 result=[]
 for line in value.split("\n"):
  stripped=line.strip()
  if not stripped or all(ch in "━─—═ " for ch in stripped):
   result.append(line); continue
  if has_emoji(line):
   result.append(line); continue
  low=stripped.lower()
  if "account overview" in low: icon="📋"
  elif "telegram id" in low: icon="🆔"
  elif "available balance" in low or low.startswith("balance"): icon="💰"
  elif "total referrals" in low: icon="👥"
  elif "referral reward" in low: icon="🎁"
  elif "deposit" in low: icon="💳"
  elif "order" in low: icon="🛒"
  elif "support" in low: icon="🎧"
  elif "price" in low: icon="💹"
  elif "status" in low: icon="📌"
  else: icon="💬"
  result.append(icon+" "+line)
 return "\n".join(result)
def ensure_button_emoji(value):
 value=clean_emoji(value)
 if has_emoji(value): return value
 return "📌 " + value
def clean_markup(markup):
 if isinstance(markup, ReplyKeyboardMarkup):
  rows=[[button.model_copy(update={"text":ensure_button_emoji(button.text)}) for button in row] for row in markup.keyboard]
  return markup.model_copy(update={"keyboard":rows})
 if isinstance(markup, InlineKeyboardMarkup):
  rows=[[button.model_copy(update={"text":ensure_button_emoji(button.text)}) for button in row] for row in markup.inline_keyboard]
  return markup.model_copy(update={"inline_keyboard":rows})
 return markup
_original_message_answer=Message.answer
async def _clean_message_answer(self, text, **kwargs):
 kwargs["reply_markup"]=clean_markup(kwargs.get("reply_markup"))
 return await _original_message_answer(self, ensure_message_emoji(text), **kwargs)
Message.answer=_clean_message_answer
_original_message_edit_text=Message.edit_text
async def _clean_message_edit_text(self, text, **kwargs):
 kwargs["reply_markup"]=clean_markup(kwargs.get("reply_markup"))
 return await _original_message_edit_text(self, ensure_message_emoji(text), **kwargs)
Message.edit_text=_clean_message_edit_text
_original_bot_send_message=Bot.send_message
async def _clean_bot_send_message(self, chat_id, text, **kwargs):
 kwargs["reply_markup"]=clean_markup(kwargs.get("reply_markup"))
 return await _original_bot_send_message(self, chat_id, ensure_message_emoji(text), **kwargs)
Bot.send_message=_clean_bot_send_message
def styled_reply_rows(rows):
 styles=("danger","primary","success")
 index=0
 result=[]
 for row in rows:
  styled=[]
  for button in row:
   styled.append(KeyboardButton(text=button.text,style=styles[index%3]))
   index+=1
  result.append(styled)
 return result
def keyboard(admin=False):
 rows=[[KeyboardButton(text="🛒 NEW ORDER"),KeyboardButton(text="💸 MONEY")],[KeyboardButton(text="💰 DEPOSIT"),KeyboardButton(text="🎧 SUPPORT")],[KeyboardButton(text="🔔 PRICE & INFO"),KeyboardButton(text="🧬 REFER & EARN")],[KeyboardButton(text="📦 MY ORDER"),KeyboardButton(text="📜 HISTORY")]]
 if admin: rows.append([KeyboardButton(text="Admin Panel")])
 return ReplyKeyboardMarkup(keyboard=styled_reply_rows(rows),resize_keyboard=True)
def order_keyboard(option_rows,admin=False):
 # During category/service selection, show only the order navigation buttons.
 return ReplyKeyboardMarkup(keyboard=styled_reply_rows(option_rows),resize_keyboard=True)
def order_back_keyboard():
 return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="⬅️ BACK",style="primary")]],resize_keyboard=True)
def normalize_button_text(value):
 text=(value or "").strip()
 while text.startswith("📌 "): text=text[2:].strip()
 return text
async def handle_order_menu(m:Message,state:FSMContext):
 choice=normalize_button_text(m.text)
 if choice=="⬅️ BACK":
  await state.clear(); await m.answer("Main Menu",reply_markup=keyboard(m.from_user.id in ADMINS)); return True
 if choice=="⬅️ MAIN MENU":
  await state.clear(); await m.answer("Main Menu",reply_markup=keyboard(m.from_user.id in ADMINS)); return True
 routes={"💸 MONEY":account,"💰 DEPOSIT":None,"🎧 SUPPORT":support,"🔔 PRICE & INFO":price_info,"🧬 REFER & EARN":None,"📦 MY ORDER":orders,"📜 HISTORY":history,"Admin Panel":admin}
 if choice=="🛒 NEW ORDER":
  await state.clear(); await services(m,state); return True
 if choice not in routes: return False
 if choice=="Admin Panel" and m.from_user.id not in ADMINS: return False
 await state.clear()
 if choice=="💰 DEPOSIT": await deposit_start(m,state)
 elif choice=="🧬 REFER & EARN": await refer(m,m.bot)
 else: await routes[choice](m)
 return True
def provider_display_name(name):
 return "SM SMM TON BOOSTER" if str(name).strip().lower()=="smmzom" else str(name)
def inline(rows):
 styles=("danger","primary","success")
 index=0
 result=[]
 for row in rows:
  styled=[]
  for t,d in row:
   styled.append(InlineKeyboardButton(text=t,callback_data=d,style=styles[index%3]))
   index+=1
  result.append(styled)
 return InlineKeyboardMarkup(inline_keyboard=result)
async def ensure_user(s,tg,ref=None):
 u=await s.get(User,tg.id)
 if u is None:
  parent=ref if ref and ref!=tg.id and await s.get(User,ref) else None
  u=User(id=tg.id,balance=Decimal("0"),referred_by=parent); s.add(u); await s.flush()
 return u
PAYMENT_PROOF_JOIN_LINK="https://t.me/sm_smm_booster"
OFFICIAL_JOIN_LINK="https://t.me/sm_smm_booster_official"
PAYMENT_PROOF_CHANNEL_ID="@sm_smm_booster"
OFFICIAL_CHANNEL_ID="@sm_smm_booster_official"
class MandatoryJoinMiddleware(BaseMiddleware):
 async def __call__(self, handler, event, data):
  user=getattr(event,"from_user",None)
  if user is None or (isinstance(event,CallbackQuery) and event.data=="join:check"):
   return await handler(event,data)
  bot=data.get("bot")
  if bot is None:
   return await handler(event,data)
  joined=True
  for channel in (OFFICIAL_CHANNEL_ID,PAYMENT_PROOF_CHANNEL_ID):
   try:
    member=await bot.get_chat_member(channel,user.id)
    if member.status not in ("creator","administrator","member") and not (member.status=="restricted" and getattr(member,"is_member",False)):
     joined=False
   except Exception as e:
    log.warning("Mandatory channel membership check failed for %s: %s",channel,str(e)[:120])
    joined=False
  if joined:
   return await handler(event,data)
  markup=InlineKeyboardMarkup(inline_keyboard=[
   [InlineKeyboardButton(text="📢 Join Official Channel",url=OFFICIAL_JOIN_LINK)],
   [InlineKeyboardButton(text="🧾 Join Payment Proof Channel",url=PAYMENT_PROOF_JOIN_LINK)],
   [InlineKeyboardButton(text="✅ আমি Join করেছি — Check করুন",callback_data="join:check")],
  ])
  message="🔒 SM SMM TON BOOSTER ব্যবহার করতে নিচের দুইটি চ্যানেলেই Join করা বাধ্যতামূলক।\n\nদুইটিতে Join করার পর Check বাটনে চাপ দিন।"
  if isinstance(event,Message):
   await event.answer(message,reply_markup=markup)
  elif isinstance(event,CallbackQuery):
   await event.answer("আগে দুইটি চ্যানেলেই Join করুন।",show_alert=True)
   try: await event.message.answer(message,reply_markup=markup)
   except Exception: pass
  return None
async def check_join(c:CallbackQuery):
 await c.answer("Membership যাচাই হচ্ছে…")
 for channel in (OFFICIAL_CHANNEL_ID,PAYMENT_PROOF_CHANNEL_ID):
  try:
   member=await c.bot.get_chat_member(channel,c.from_user.id)
   if member.status not in ("creator","administrator","member") and not (member.status=="restricted" and getattr(member,"is_member",False)):
    return await c.message.answer("❌ দুইটি চ্যানেলেই Join করা হয়নি। Join করে আবার Check করুন。",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📢 Official Channel",url=OFFICIAL_JOIN_LINK)],[InlineKeyboardButton(text="🧾 Payment Proof Channel",url=PAYMENT_PROOF_JOIN_LINK)],[InlineKeyboardButton(text="✅ Check Again",callback_data="join:check")]]))
  except Exception:
   return await c.message.answer("⚠️ Membership যাচাই করা যাচ্ছে না। Admin-কে দুই চ্যানেলেই bot Admin করতে বলুন।")
 await c.message.answer("✅ দুইটি চ্যানেলেই Join নিশ্চিত হয়েছে। এখন /start দিয়ে বট ব্যবহার করুন।",reply_markup=keyboard(c.from_user.id in ADMINS))
async def back_to_main(m:Message,state:FSMContext):
 await state.clear()
 await m.answer("Main Menu",reply_markup=keyboard(m.from_user.id in ADMINS))

async def start(m:Message):
 p=(m.text or "").split(maxsplit=1); ref=int(p[1]) if len(p)>1 and p[1].isdigit() else None
 async with Session() as s: await ensure_user(s,m.from_user,ref); await s.commit()
 await m.answer("  <b>WELCOME TO SM SMM TON BOOSTER</b>\n━━━━━━━━━━━━━━━━━━━━\n মার্কেটের সেরা সার্ভিস ও প্রতিযোগিতামূলক দাম\n সহজ অর্ডার ও ডিপোজিট সিস্টেম\n bKash / Nagad Manual Deposit\n দ্রুত Support\n━━━━━━━━━━━━━━━━━━━━\n নিচের মেনু থেকে প্রয়োজনীয় অপশন নির্বাচন করুন।",parse_mode="HTML",reply_markup=keyboard(m.from_user.id in ADMINS))
async def services(m:Message,state:FSMContext):
 async with Session() as s:
  cats=(await s.scalars(select(Category).where(Category.active.is_(True),Category.kind!="topup").order_by(Category.id))).all()
 if not cats: return await m.answer("No service categories available yet.",reply_markup=keyboard(m.from_user.id in ADMINS))
 await state.set_state(Steps.order_category)
 await m.answer(" NEW ORDER\\nনিচের মেনু থেকে ক্যাটাগরি নির্বাচন করুন।",reply_markup=order_keyboard([[KeyboardButton(text=c.name)] for c in cats]+[[KeyboardButton(text="⬅️ MAIN MENU")]],m.from_user.id in ADMINS))
async def order_category_text(m:Message,state:FSMContext):
 if await handle_order_menu(m,state): return
 name=normalize_button_text(m.text)
 async with Session() as s:
  cat=await s.scalar(select(Category).where(Category.name==name,Category.active.is_(True),Category.kind!="topup"))
  if not cat: return await m.answer("সঠিক ক্যাটাগরি নির্বাচন করুন।")
  items=(await s.scalars(select(Service).where(Service.category_id==cat.id,Service.active.is_(True)).order_by(Service.id))).all()
 if not items: return await m.answer("এই ক্যাটাগরিতে এখনো কোনো active service নেই।")
 await state.update_data(order_category_id=cat.id)
 await state.set_state(Steps.order_service)
 await m.answer(f" {cat.name}\\nনিচ থেকে সার্ভিস নির্বাচন করুন।",reply_markup=order_keyboard([[KeyboardButton(text=v.name)] for v in items]+[[KeyboardButton(text="⬅️ BACK TO CATEGORIES")]],m.from_user.id in ADMINS))
async def order_service_text(m:Message,state:FSMContext):
 if await handle_order_menu(m,state): return
 name=normalize_button_text(m.text)
 data=await state.get_data()
 if name=="⬅️ BACK TO CATEGORIES":
  await state.clear(); return await services(m,state)
 async with Session() as s:
  v=await s.scalar(select(Service).where(Service.category_id==data.get("order_category_id"),Service.name==name,Service.active.is_(True)))
 if not v: return await m.answer("সঠিক সার্ভিস নির্বাচন করুন।")
 async with Session() as s: cat=await s.get(Category,v.category_id)
 is_telegram=bool(cat and "telegram" in cat.name.lower())
 await state.update_data(service_id=v.id,is_telegram_service=is_telegram)
 if v.pricing_type=="fixed":
  await state.update_data(quantity=1,estimated_total=str(Decimal(v.price_per_1000).quantize(Decimal("0.01"))))
  await state.set_state(Steps.target)
  await m.answer(f" {v.name}\\n Price: {Decimal(v.price_per_1000):.2f} BDT\\nআপনার Free Fire Player UID দিন।",reply_markup=keyboard(m.from_user.id in ADMINS))
 else:
  await state.set_state(Steps.qty)
  await m.answer(f" {v.name}\\n Rate: {Decimal(v.price_per_1000):.2f} BDT / 1K\\n Minimum: {v.min_quantity}\\n Maximum: {v.max_quantity}\\nQuantity লিখুন।",reply_markup=order_back_keyboard())
async def price_info(m:Message):
 async with Session() as s:
  cats=(await s.scalars(select(Category).where(Category.active.is_(True),Category.kind!="topup").order_by(Category.id))).all()
  lines=[]
  for cat in cats:
   items=(await s.scalars(select(Service).where(Service.category_id==cat.id,Service.active.is_(True)).order_by(Service.id))).all()
   if not items: continue
   lines.append(f"<b>{html.escape(cat.name)}</b>")
   for v in items:
    service_name=html.escape(v.name)
    if v.pricing_type=="fixed":
     lines.append(f"  • {service_name}\n     Price: <b>{Decimal(v.price_per_1000):.2f} BDT</b>")
    else:
     lines.append(f"  • {service_name}\n     Rate: <b>{Decimal(v.price_per_1000):.4f} BDT / 1K</b>\n     Min: {v.min_quantity} ·  Max: {v.max_quantity}")
   lines.append("")
 if not lines:
  return await m.answer("ℹ এখনো কোনো active SMM category বা service-এর Price Info নেই।")
 header="<b>PRICE &amp; INFO</b>\n━━━━━━━━━━━━━━━━━━━━\n"
 footer="\n━━━━━━━━━━━━━━━━━━━━\nসর্বশেষ আপডেটেড দাম ও সার্ভিসের তথ্য এখানে দেখানো হচ্ছে।"
 # Telegram allows at most 4096 characters per message. Split at service-line
 # boundaries so every category/service remains readable and every message is valid HTML.
 max_chars=3500
 chunks=[]
 current=[]
 current_len=len(header)+len(footer)
 for line in lines:
  line_len=len(line)+1
  if current and current_len+line_len>max_chars:
   chunks.append("\n".join(current))
   current=[]
   current_len=len(header)+len(footer)
  current.append(line)
  current_len+=line_len
 if current:
  chunks.append("\n".join(current))
 for index,chunk in enumerate(chunks):
  ending=footer if index==len(chunks)-1 else "\n(পরবর্তী মেসেজে আরও সার্ভিসের দাম আছে।)"
  await m.answer(header+chunk+ending,parse_mode="HTML")

async def category(c:CallbackQuery,state:FSMContext):
 if c.data.startswith("group:"):
  kind=c.data.split(":",1)[1]
  async with Session() as s: cats=(await s.scalars(select(Category).where(Category.active.is_(True),Category.kind==kind).order_by(Category.id))).all()
  if not cats: await c.answer("No categories available",show_alert=True); return
  await c.message.answer("Choose a category:",reply_markup=inline([[(v.name,f"cat:{v.id}")] for v in cats]))
  await c.answer(); return
 cid=int(c.data.split(":")[1])
 async with Session() as s:
  cat=await s.get(Category,cid); rows=(await s.scalars(select(Service).where(Service.category_id==cid,Service.active.is_(True)).order_by(Service.id))).all()
 if not cat or not cat.active: await c.answer("Unavailable",show_alert=True); return
 await state.update_data(order_category_id=cid)
 await state.set_state(Steps.order_service)
 if not rows: await c.message.answer("No active services in this category.")
 else: await c.message.answer(f"{cat.name}: choose a service",reply_markup=inline([[(f"{v.name} · {v.price_per_1000}/1000",f"svc:{v.id}")] for v in rows]))
 await c.answer()
async def choose_service(c:CallbackQuery,state:FSMContext):
 sid=int(c.data.split(":")[1])
 async with Session() as s: v=await s.get(Service,sid)
 if not v or not v.active: await c.answer("Service unavailable",show_alert=True); return
 await state.update_data(service_id=sid)
 if v.pricing_type=="fixed":
  await state.update_data(quantity=1,estimated_total=str(Decimal(v.price_per_1000).quantize(Decimal("0.01"))))
  await state.set_state(Steps.target)
  prompt="আপনার Target Link দিন।" if v.provider_service_id else "আপনার Free Fire Player UID দিন।"
  await c.message.answer(f" <b>{v.name}</b>\n Price: <b>{Decimal(v.price_per_1000):.2f} BDT</b>\n\n{prompt}",parse_mode="HTML",reply_markup=order_back_keyboard())
 else:
  await state.set_state(Steps.qty)
  await c.message.answer(f" <b>Enter Quantity</b>\n\n Service: <b>{v.name}</b>\n Rate: <b>{Decimal(v.price_per_1000):.2f} BDT / 1K</b>\n Minimum: <b>{v.min_quantity}</b>\n Maximum: <b>{v.max_quantity}</b>\n\nশুধু quantity number লিখুন।",parse_mode="HTML",reply_markup=order_back_keyboard())
 await c.answer()
async def quantity(m:Message,state:FSMContext):
 data=await state.get_data()
 raw=normalize_button_text(m.text)
 if raw in ("⬅️ BACK","⬅ BACK TO CATEGORIES"):
  cid=data.get("order_category_id")
  async with Session() as s: items=(await s.scalars(select(Service).where(Service.category_id==cid,Service.active.is_(True)).order_by(Service.id))).all()
  await state.set_state(Steps.order_service)
  return await m.answer("সার্ভিস নির্বাচন করুন:",reply_markup=order_keyboard([[KeyboardButton(text=v.name)] for v in items]+[[KeyboardButton(text="⬅️ BACK TO CATEGORIES")]]))
 async with Session() as s: v=await s.get(Service,data.get("service_id"))
 if not v or not v.active:
  await state.clear(); return await m.answer("এই সার্ভিসটি এখন unavailable।",reply_markup=keyboard(m.from_user.id in ADMINS))
 raw=normalize_button_text(m.text)
 if not raw.isascii() or not raw.isdigit():
  return await m.answer(" <b>Invalid Quantity</b>\nQuantity শুধু সংখ্যা দিয়ে লিখুন। উদাহরণ:\n<code>1000</code>",parse_mode="HTML")
 q=int(raw)
 if q<v.min_quantity or q>v.max_quantity:
  return await m.answer(f" Quantity সীমার বাইরে।\nMinimum: {v.min_quantity}\nMaximum: {v.max_quantity}")
 total=(Decimal(q)*Decimal(v.price_per_1000)/Decimal(1000)).quantize(Decimal("0.01"))
 await state.update_data(quantity=q,estimated_total=str(total))
 await state.set_state(Steps.target)
 if data.get("is_telegram_service"):
  await m.answer(f" <b>Telegram Channel Post Link দিন</b>\n\n Quantity: <b>{q}</b>\n Order Cost: <b>{total:.2f} BDT</b>\n\nআপনার Telegram channel-এর নির্দিষ্ট post-এর link পাঠান।\nExample:\n<code>https://t.me/channelname/123</code>\n\nনিচে শুধু Back বাটন থাকবে।",parse_mode="HTML",reply_markup=order_back_keyboard())
 else:
  await m.answer(f" <b>Submit Target Link</b>\n\n Quantity: <b>{q}</b>\n Order Cost: <b>{total:.2f} BDT</b>\n\nএখন post/profile/video-এর সম্পূর্ণ public link পাঠান।\nExample:\n<code>https://t.me/example/123</code>",parse_mode="HTML",reply_markup=order_back_keyboard())
async def target(m:Message,state:FSMContext):
 link=normalize_button_text(m.text)
 data=await state.get_data()
 if link=="⬅️ BACK":
  async with Session() as s: v=await s.get(Service,data.get("service_id"))
  if not v or not v.active:
   await state.clear(); return await m.answer("Service unavailable.",reply_markup=keyboard(m.from_user.id in ADMINS))
  if v.pricing_type=="fixed":
   async with Session() as s: items=(await s.scalars(select(Service).where(Service.category_id==data.get("order_category_id"),Service.active.is_(True)).order_by(Service.id))).all()
   await state.set_state(Steps.order_service)
   return await m.answer("সার্ভিস নির্বাচন করুন:",reply_markup=order_keyboard([[KeyboardButton(text=x.name)] for x in items]+[[KeyboardButton(text="⬅️ BACK TO CATEGORIES")]]))
  await state.set_state(Steps.qty)
  return await m.answer(f" <b>{v.name}</b>\n Rate: <b>{Decimal(v.price_per_1000):.2f} BDT / 1K</b>\n Minimum: <b>{v.min_quantity}</b>\n Maximum: <b>{v.max_quantity}</b>\n\nQuantity লিখুন।",parse_mode="HTML",reply_markup=order_back_keyboard())
 async with Session() as s: v=await s.get(Service,data.get("service_id"))
 if v and (v.provider_type or "").strip().lower() in ("subscription","subscriptions"):
  valid=bool(link) and len(link)<=1000 and " " not in link
 elif v and v.pricing_type=="fixed" and not v.provider_service_id:
  if not link.isdigit() or not 6<=len(link)<=15: return await m.answer(" সঠিক Free Fire Player UID দিন (৬–১৫ সংখ্যার)।")
 elif v and v.pricing_type=="fixed" and v.provider_service_id:
  u=urlparse(link)
  if u.scheme not in ("https","http") or not u.netloc or " " in link or len(link)>1000:
   return await m.answer("সঠিক Target Link পাঠান।")
 else:
  try:
   u=urlparse(link)
   if data.get("is_telegram_service"):
    parts=[p for p in u.path.split("/") if p]
    valid=u.scheme=="https" and u.netloc.lower() in ("t.me","www.t.me","telegram.me") and len(parts)>=2 and parts[-1].isdigit() and " " not in link and len(link)<=1000
   else:
    valid=u.scheme in ("https","http") and bool(u.netloc) and " " not in link and len(link)<=1000
  except Exception: valid=False
  if not valid:
   if data.get("is_telegram_service"): return await m.answer(" সঠিক Telegram channel post link দিন। Example: https://t.me/channelname/123")
   return await m.answer(" Invalid Link. সম্পূর্ণ https:// link পাঠান।")
 if not v or not v.active:
  await state.clear(); return await m.answer("Service unavailable. আবার NEW ORDER থেকে শুরু করুন।",reply_markup=keyboard(m.from_user.id in ADMINS))
 q=int(data["quantity"]); total=(Decimal(v.price_per_1000).quantize(Decimal("0.01")) if v.pricing_type=="fixed" else (Decimal(q)*Decimal(v.price_per_1000)/Decimal(1000)).quantize(Decimal("0.01")))
 await state.update_data(target=link,estimated_total=str(total))
 ptype=(v.provider_type or "Default").strip().lower()
 extra_specs={
  "custom comments":("comments","আপনার comments-গুলো আলাদা লাইনে পাঠান।"),
  "comments":("comments","আপনার comments-গুলো আলাদা লাইনে পাঠান।"),
  "keywords":("keywords","Keywords আলাদা লাইনে পাঠান।"),
  "usernames":("usernames","Usernames আলাদা লাইনে পাঠান।"),
  "mentions hashtag":("hashtag","Hashtag পাঠান (যেমন #example)।"),
  "hashtag":("hashtag","Hashtag পাঠান (যেমন #example)।"),
  "mentions user followers":("username","Source username বা profile URL পাঠান।"),
  "username":("username","Source username বা profile URL পাঠান।"),
  "mentions media likers":("media","Media URL পাঠান।"),
  "media":("media","Media URL পাঠান।"),
  "poll":("answer_number","Poll-এর answer number পাঠান।")
 }
 if ptype in ("subscription","subscriptions"):
  await state.update_data(provider_extra_key="subscription")
  await state.set_state(Steps.provider_extra)
  return await m.answer("Subscription details এই format-এ পাঠান:\nusername | min | max | delay\nExample: example_user | 10 | 100 | 0",reply_markup=order_back_keyboard())
 if ptype in extra_specs:
  key,prompt=extra_specs[ptype]
  await state.update_data(provider_extra_key=key)
  await state.set_state(Steps.provider_extra)
  return await m.answer(prompt,reply_markup=order_back_keyboard())
 await m.answer(f" <b>Confirm Your Order</b>\n━━━━━━━━━━━━━━━━━━━━\n Service: <b>{v.name}</b>\n"+(f" Quantity: <b>{q}</b>\n" if v.pricing_type!="fixed" else "")+f" Player UID / Target: <code>{link}</code>\n Total Cost: <b>{total:.2f} BDT</b>\n\nConfirm করলে ব্যালেন্স থেকে টাকা কেটে Admin Pending হবে।",parse_mode="HTML",reply_markup=inline([[("⬅️ Back","order:back"),(" Confirm Order","order:confirm"),(" Cancel","order:cancel")]]))
async def provider_extra_input(m:Message,state:FSMContext):
 data=await state.get_data()
 key=data.get("provider_extra_key")
 value=normalize_button_text(m.text)
 if value=="⬅️ BACK":
  await state.set_state(Steps.target)
  return await m.answer("আগের Target Link আবার পাঠান।",reply_markup=order_back_keyboard())
 if not value: return await m.answer("তথ্য খালি রাখা যাবে না। আবার পাঠান।")
 if key=="subscription":
  parts=[x.strip() for x in value.split("|")]
  if len(parts)!=4 or not parts[0] or not all(x.isdigit() for x in parts[1:]):
   return await m.answer("Format: username | min | max | delay")
  mn,mx,delay=map(int,parts[1:])
  if mn<1 or mx<mn or mx>10000000 or delay not in (0,5,10,15,30,60,90,120,150,180,210,240,270,300,360,420,480,540,600):
   return await m.answer("Min/max/delay সঠিক নয়। Delay: 0, 5, 10 ... 600 minutes.")
  value={"username":parts[0],"min":str(mn),"max":str(mx),"delay":str(delay)}
 await state.update_data(provider_extra_value=value)
 data=await state.get_data()
 async with Session() as s: v=await s.get(Service,int(data["service_id"]))
 if not v or not v.active:
  await state.clear(); return await m.answer("Service unavailable. আবার NEW ORDER থেকে শুরু করুন।",reply_markup=keyboard(m.from_user.id in ADMINS))
 q=int(data["quantity"])
 total=(Decimal(v.price_per_1000).quantize(Decimal("0.01")) if v.pricing_type=="fixed" else (Decimal(q)*Decimal(v.price_per_1000)/Decimal(1000)).quantize(Decimal("0.01")))
 display=value if isinstance(value,str) else " | ".join(value.values())
 await m.answer(f" <b>Confirm Your Order</b>\n━━━━━━━━━━━━━━━━━━━━\n Service: <b>{v.name}</b>\n Quantity: <b>{q}</b>\n Target: <code>{data['target']}</code>\n Extra: <code>{html.escape(display[:1200])}</code>\n Total Cost: <b>{total:.2f} BDT</b>\n\nConfirm করলে ব্যালেন্স থেকে টাকা কেটে Provider-এ অর্ডার পাঠানো হবে।",parse_mode="HTML",reply_markup=inline([[("⬅️ Back","order:back"),(" Confirm Order","order:confirm"),(" Cancel","order:cancel")]]))
async def order_confirm(c:CallbackQuery,state:FSMContext):
 data=await state.get_data()
 if not all(k in data for k in ("service_id","quantity","target")):
  await state.clear(); return await c.answer("Order session expired. আবার শুরু করুন।",show_alert=True)
 async with Session() as s:
  u=await s.get(User,c.from_user.id); v=await s.get(Service,int(data["service_id"]))
  if not u or not v or not v.active: return await c.answer("User/service unavailable",show_alert=True)
  if not v.provider_service_id or not v.provider_server_id: return await c.answer("এই সার্ভিসটি Provider-এ যুক্ত নয়। Admin-কে জানান।",show_alert=True)
  q=int(data["quantity"])
  if q<v.min_quantity or q>v.max_quantity: return await c.answer("Quantity limit changed. Please retry.",show_alert=True)
  total=(Decimal(v.price_per_1000).quantize(Decimal("0.01")) if v.pricing_type=="fixed" else (Decimal(q)*Decimal(v.price_per_1000)/Decimal(1000)).quantize(Decimal("0.01")))
  if Decimal(u.balance)<total:
   await c.answer("Insufficient balance. আগে Deposit করুন।",show_alert=True)
   await c.message.answer(f"পর্যাপ্ত Balance নেই।\nOrder Cost: {total:.2f} BDT\nAvailable: {Decimal(u.balance):.2f} BDT",reply_markup=keyboard(c.from_user.id in ADMINS))
   await state.clear(); return
  server=await s.get(ProviderServer,v.provider_server_id)
  if not server or not server.active or not server.api_url or not server.api_key:
   return await c.answer("Provider API এখন configured নয়। অর্ডার নেওয়া হয়নি।",show_alert=True)
  u.balance=Decimal(u.balance)-total
  row=Order(user_id=c.from_user.id,service_id=v.id,quantity=q,total=total,target=data["target"],status="submitting")
  s.add(row); await s.commit(); await s.refresh(row)
  oid=row.id; bal=u.balance; service_name=v.name; provider_id=v.provider_service_id; provider_type=(v.provider_type or "Default").strip().lower()
 await state.clear()
 # Acknowledge the Telegram callback immediately; provider work continues after the user sees Pending.
 try: await c.answer("Order received — processing…")
 except Exception: pass
 await c.message.edit_text(f"⏳ <b>YOUR ORDER IS PENDING</b>\\n━━━━━━━━━━━━━━━━━━━━\\n Service: <b>{service_name}</b>\\n Quantity: <b>{q}</b>\\n Paid: <b>{total:.2f} BDT</b>\\n Status: <b>Pending</b>\\n\\nআপনার অর্ডার Provider-এ পাঠানো হচ্ছে…",parse_mode="HTML")
 try:
  provider_params={"action":"add","service":provider_id}
  extra_key=data.get("provider_extra_key"); extra_value=data.get("provider_extra_value")
  if provider_type in ("subscription","subscriptions"):
   if not isinstance(extra_value,dict): raise RuntimeError("Subscription details missing")
   provider_params.update(extra_value)
  else:
   provider_params["link"]=data["target"]
   if provider_type not in ("package",) and extra_key not in ("comments","usernames"):
    provider_params["quantity"]=str(q)
   if extra_key and extra_value is not None: provider_params[extra_key]=str(extra_value)
  result=await provider_request(server.api_url,server.api_key,provider_params)
  if not isinstance(result,dict) or not result.get("order"):
   raise RuntimeError(str(result.get("error","Provider order was not accepted")) if isinstance(result,dict) else "Invalid provider response")
  external_id=str(result["order"])
  async with Session() as s:
   row=await s.get(Order,oid); row.provider_order_id=external_id; row.status="processing"; await s.commit()
  await c.message.edit_text(f" <b>Order Submitted Successfully</b>\n━━━━━━━━━━━━━━━━━━━━\n Order ID: <code>{external_id}</code>\n Service: <b>{service_name}</b>\n Quantity: <b>{q}</b>\n Paid: <b>{total:.2f} BDT</b>\n Status: <b>Processing</b>\n Balance: <b>{bal:.2f} BDT</b>",parse_mode="HTML")
  await c.bot.send_message(c.from_user.id,"Main Menu থেকে পরবর্তী কাজ নির্বাচন করুন।",reply_markup=keyboard(c.from_user.id in ADMINS))
  for aid in ADMINS:
   try: await c.bot.send_message(aid,f"Auto order sent ✓\nLocal Order: #{oid}\nProvider Order: {external_id}\nUser: {c.from_user.id}\nService: {service_name}\nQuantity: {q}\nPaid: {total:.2f} BDT")
   except Exception: pass
  # Payment Proof channel: send only after provider returns its real order ID.
  proof_channel=os.getenv("PAYMENT_PROOF_CHANNEL_ID","").strip()
  if proof_channel:
   try:
    await c.bot.send_message(proof_channel,f"✅ ORDER ACCEPTED\n━━━━━━━━━━━━━━━━━━━━\nProvider Order ID: <code>{html.escape(external_id)}</code>\nService: <b>{html.escape(service_name)}</b>\nQuantity: <b>{q}</b>\nPaid: <b>{total:.2f} BDT</b>\nStatus: Processing",parse_mode="HTML")
   except Exception as notify_error:
    log.warning("Payment Proof channel notification failed for provider order %s: %s",external_id,str(notify_error)[:160])
  # callback was already acknowledged before the provider request
 except Exception as e:
  async with Session() as s:
   row=await s.get(Order,oid); u=await s.get(User,c.from_user.id)
   if row and row.status=="submitting":
    row.status="cancelled"
    if u: u.balance=Decimal(u.balance or 0)+total
    await s.commit()
  await c.message.edit_text(" Provider order failed. আপনার টাকা Balance-এ ফেরত দেওয়া হয়েছে।\nকারণ: "+str(e)[:250])
   await c.bot.send_message(c.from_user.id,"Main Menu থেকে পরবর্তী কাজ নির্বাচন করুন।",reply_markup=keyboard(c.from_user.id in ADMINS))
   try: await c.answer("Provider rejected order",show_alert=True)
   except Exception: pass
async def order_back(c:CallbackQuery,state:FSMContext):
 await c.answer()
 data=await state.get_data()
 if data.get("provider_extra_key"):
  await state.set_state(Steps.provider_extra)
  key=data.get("provider_extra_key")
  prompts={"comments":"আপনার comments-গুলো আলাদা লাইনে পাঠান।","keywords":"Keywords আলাদা লাইনে পাঠান।","usernames":"Usernames আলাদা লাইনে পাঠান।","hashtag":"Hashtag পাঠান।","username":"Source username বা profile URL পাঠান।","media":"Media URL পাঠান।","answer_number":"Poll-এর answer number পাঠান।","subscription":"username | min | max | delay পাঠান।"}
  await c.message.edit_text(prompts.get(key,"আগের তথ্য আবার পাঠান।"),reply_markup=order_back_keyboard())
 else:
  await state.set_state(Steps.target)
  await c.message.edit_text("আগের Target Link / UID আবার পাঠান।",reply_markup=order_back_keyboard())
async def order_cancel(c:CallbackQuery,state:FSMContext):
 await state.clear(); await c.message.edit_text(" Order cancelled. কোনো টাকা কাটা হয়নি।"); await c.answer()

async def account(m:Message):
 async with Session() as s:
  u=await s.get(User,m.from_user.id)
  if u is None: u=await ensure_user(s,m.from_user); await s.commit()
  rewards=Decimal(u.referral_rewards or 0)
  referrals=await s.scalar(select(func.count()).select_from(User).where(User.referred_by==m.from_user.id))
  balance_now=Decimal(u.balance or 0)
 await m.answer(f" <b>Account Overview</b>\n━━━━━━━━━━━━━━━━━━━━\n Telegram ID: <code>{u.id}</code>\n Available Balance: <b>{balance_now:.2f} BDT</b>\n Total Referrals: <b>{referrals or 0}</b>\n Referral Rewards: <b>{rewards:.2f} BDT</b>",parse_mode="HTML")
async def balance(m:Message):
 async with Session() as s: u=await s.get(User,m.from_user.id)
 await m.answer(f"Balance: {u.balance if u else 0}")
async def orders(m:Message):
 async with Session() as s: rows=(await s.scalars(select(Order).where(Order.user_id==m.from_user.id).order_by(Order.id.desc()).limit(10))).all()
 if not rows: return await m.answer(" এখনো কোনো Order নেই।")
 labels={"pending_manual":"Pending review","processing":"Processing","completed":"Completed","cancelled":"Cancelled"}
 await m.answer(" <b>My Recent Orders</b>\n━━━━━━━━━━━━━━━━━━━━\n"+"\n".join(f" #{o.provider_order_id or o.id} · {o.quantity} units · {Decimal(o.total):.2f} BDT · {labels.get(o.status,o.status)}" for o in rows),parse_mode="HTML")
async def build_history_page(user_id:int,page:int):
 page=max(0,page); page_size=5
 async with Session() as s:
  deposits=(await s.scalars(select(Deposit).where(Deposit.user_id==user_id).order_by(Deposit.created_at.desc(),Deposit.id.desc()))).all()
  orders_rows=(await s.scalars(select(Order).where(Order.user_id==user_id).order_by(Order.created_at.desc(),Order.id.desc()))).all()
  checkouts=(await s.scalars(select(DepositCheckout).where(DepositCheckout.deposit_id.in_([d.id for d in deposits])))).all() if deposits else []
  checkout_by_deposit={x.deposit_id:x for x in checkouts}
  services_by_id={}
  for o in orders_rows:
   if o.service_id not in services_by_id: services_by_id[o.service_id]=await s.get(Service,o.service_id)
 events=[]
 for d in deposits: events.append((d.created_at,"deposit",d,checkout_by_deposit.get(d.id)))
 for o in orders_rows: events.append((o.created_at,"order",o,services_by_id.get(o.service_id)))
 events.sort(key=lambda x:(x[0] or datetime.min,getattr(x[2],"id",0)),reverse=True)
 total_pages=max(1,(len(events)+page_size-1)//page_size); page=min(page,total_pages-1)
 selected=events[page*page_size:(page+1)*page_size]
 lines=["📜 সম্পূর্ণ Transaction History","━━━━━━━━━━━━━━━━━━━━"]
 if not selected: lines.append("📭 এখনো কোনো Deposit বা Order History নেই।")
 for created,kind,row,extra in selected:
  stamp=created.strftime("%d-%m-%Y %H:%M") if created else "সময় সংরক্ষিত নেই"
  if kind=="deposit":
   ck=extra
   lines.extend([f"💳 Deposit ID: #{row.id}",f"💰 Amount: {Decimal(row.amount):.2f} BDT",f"📌 Status: {str(row.status).replace('_',' ').title()}",f"🏦 Method: {(ck.method if ck and ck.method else row.method or 'N/A')}",f"💳 Payment Type: {(ck.payment_type.replace('_',' ').title() if ck and ck.payment_type else 'N/A')}",f"📱 Sender: {(ck.sender_phone if ck and ck.sender_phone else 'N/A')}",f"🧾 TrxID: {(ck.trx_id if ck and ck.trx_id else 'Not submitted')}",f"🕒 Date: {stamp}","━━━━━━━━━━━━━━━━━━━━"])
  else:
   svc=extra
   lines.extend([f"🛒 Order ID: {row.provider_order_id or row.id}",f"🔖 Local Reference: #{row.id}",f"📦 Service: {svc.name if svc else 'Service unavailable'}",f"🔢 Quantity: {row.quantity}",f"💰 Paid: {Decimal(row.total):.2f} BDT",f"📌 Status: {str(row.status).replace('_',' ').title()}",f"🕒 Date: {stamp}","━━━━━━━━━━━━━━━━━━━━"])
 lines.append(f"📄 Page {page+1}/{total_pages} · Total Records: {len(events)}")
 nav=[]
 if page>0: nav.append(("⬅️ Previous",f"history:{page-1}"))
 if page<total_pages-1: nav.append(("➡️ Next",f"history:{page+1}"))
 return "\\n".join(lines),inline([nav]) if nav else None
async def history(m:Message):
 body,markup=await build_history_page(m.from_user.id,0)
 await m.answer(body,reply_markup=markup)
async def history_page(c:CallbackQuery):
 try: page=int(c.data.split(":",1)[1])
 except Exception: return await c.answer("Invalid page",show_alert=True)
 body,markup=await build_history_page(c.from_user.id,page)
 await c.message.edit_text(body,reply_markup=markup)
 await c.answer()
async def get_min_deposit(s):
 setting=await s.get(SystemSetting,"min_deposit")
 return Decimal(setting.value) if setting and setting.value else Decimal("50")
async def deposit_start(m:Message,state:FSMContext):
 async with Session() as s: minimum=await get_min_deposit(s)
 await state.set_state(Steps.deposit)
 await m.answer(f" Add Balance\n\nআপনি কত টাকা deposit করতে চান, amount লিখুন।\n\n Minimum Deposit: {minimum:.2f} BDT\n Example: 100\n\n↩ Cancel করতে /cancel লিখুন।")
async def deposit_amount(m:Message,state:FSMContext):
 async with Session() as s: minimum=await get_min_deposit(s)
 try:
  raw=(m.text or "").strip()
  a=Decimal(raw)
  if not a.is_finite() or a<minimum or a>25000 or a.as_tuple().exponent < -2: raise InvalidOperation()
 except (InvalidOperation,ValueError):
  return await m.answer(f" সঠিক Amount লিখুন।\\n Minimum: {minimum:.2f} BDT\\n Maximum: 25000.00 BDT\\nExample: 100")
 async with Session() as s:
  row=Deposit(user_id=m.from_user.id,amount=a.quantize(Decimal("0.01")),method="manual",status="pending_payment")
  s.add(row)
  await s.flush()
  checkout=DepositCheckout(deposit_id=row.id,token=secrets.token_urlsafe(32),status="choose_method")
  s.add(checkout)
  await s.commit()
 for aid in ADMINS:
  try:
   await m.bot.send_message(aid,f"🆕 নতুন Deposit Request\\n👤 User ID: {m.from_user.id}\\n💰 Amount: {a.quantize(Decimal('0.01')):.2f} BDT\\n🧾 Deposit ID: #{row.id}\\n⏳ Status: Payment submission pending")
  except Exception: pass
 await state.clear()
 amount_text=f"{a.quantize(Decimal('0.01')):.2f}"
 base=os.getenv("PUBLIC_BASE_URL","").rstrip("/")
 checkout_url=f"{base}/checkout/{checkout.token}" if base else ""
 async with Session() as s:
  u=await s.get(User,m.from_user.id)
  current_balance=Decimal(u.balance or 0) if u else Decimal("0")
 await m.answer(f" <b>DEPOSIT SUMMARY</b>\n━━━━━━━━━━━━━━━━━━━━\n Telegram ID: <code>{m.from_user.id}</code>\n Current Balance: <b>{current_balance:.2f} BDT</b>\n Deposit Amount: <b>{amount_text} BDT</b>\n Payment ID: <code>#{row.id}</code>\n Status: <b>Pending Payment</b>\n━━━━━━━━━━━━━━━━━━━━\n নিচের <b>PAY NOW</b> বাটনে চাপ দিয়ে Admin Panel থেকে চালু রাখা যেকোনো Payment Method নির্বাচন করুন। টাকা পাঠিয়ে Sender Number ও TrxID জমা দিন। Admin যাচাই করে Approve করলে Balance যোগ হবে।",parse_mode="HTML",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=" PAY NOW",url=checkout_url,style="success")]]) if checkout_url else keyboard(m.from_user.id in ADMINS))
async def run_broadcast(bot:Bot,admin_id:int,message_text:str):
 sent=0; failed=0
 try:
  async with Session() as s:
   user_ids=(await s.scalars(select(User.id).order_by(User.id))).all()
  total=len(user_ids)
  for index,uid in enumerate(user_ids,1):
   try:
    await bot.send_message(uid,message_text)
    sent+=1
   except Exception as e:
    retry_after=getattr(e,"retry_after",None)
    if retry_after:
     await asyncio.sleep(float(retry_after)+0.5)
     try:
      await bot.send_message(uid,message_text); sent+=1
     except Exception: failed+=1
    else: failed+=1
   if index%20==0: await asyncio.sleep(1)
  await bot.send_message(admin_id,f"📢 Broadcast সম্পন্ন।\\nমোট: {total}\\nপৌঁছেছে: {sent}\\nব্যর্থ: {failed}")
 except Exception:
  log.exception("Broadcast worker failed")
  try: await bot.send_message(admin_id,f"Broadcast worker error. সফলভাবে পাঠানো হয়েছে: {sent}; ব্যর্থ: {failed}")
  except Exception: pass
async def broadcast_draft(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 body=(m.text or "").strip()
 if not body: return await m.answer("খালি Broadcast পাঠানো যাবে না। Text লিখুন।")
 if len(body)>4000: return await m.answer("Telegram message সর্বোচ্চ 4000 characters রাখুন।")
 await state.update_data(broadcast_text=body)
 await state.set_state(Steps.broadcast_confirm)
 preview=body if len(body)<=3000 else body[:3000]+"…"
 await m.answer("📢 <b>Broadcast Preview</b>\\n━━━━━━━━━━━━━━━━━━━━\\n"+html.escape(preview)+"\\n━━━━━━━━━━━━━━━━━━━━\\nএটি সব registered user-কে পাঠানো হবে। পাঠানোর আগে নিশ্চিত করুন।",parse_mode="HTML",reply_markup=inline([[( "✅ Confirm Send","adm:broadcast_send"),("❌ Cancel","adm:broadcast_cancel")]]))
async def admin(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 await m.answer(" <b>SM SMM TON BOOSTER — Admin Panel</b>",parse_mode="HTML",reply_markup=inline([[(" Pending Deposits","adm:deposits"),(" Pending Orders","adm:orders")],[(" SMMRX API Setup","adm:provider"),(" Sync Catalog","adm:sync")],[(" Markup +2/1K","adm:markup"),(" Provider Status","adm:servers")],[(" Edit Deposit Settings","adm:editdeposit")],[(" Referral Bonus %","adm:referral")],[(" 📢 Broadcast","adm:broadcast")]]))
async def deposit_review(c:CallbackQuery):
 if c.from_user.id not in ADMINS: return await c.answer("Unauthorized",show_alert=True)
 action,raw=c.data.split(":",1); dep_id=int(raw)
 referral_notice=None
 async with Session() as s:
  d=await s.scalar(select(Deposit).where(Deposit.id==dep_id).with_for_update())
  if not d: await c.answer("Deposit not found",show_alert=True); return
  if d.status!="pending_review": await c.answer("Already processed",show_alert=True); return
  if action=="dapprove":
   u=await s.get(User,d.user_id)
   if not u: await c.answer("User not found",show_alert=True); return
   previous_balance=Decimal(u.balance or 0)
   added_amount=Decimal(d.amount)
   u.balance=previous_balance+added_amount
   current_balance=u.balance
   d.status="approved"
   if u.referred_by:
    parent=await s.get(User,u.referred_by)
    if parent:
     setting=await s.get(SystemSetting,"referral_percent")
     referral_percent=Decimal(setting.value) if setting and setting.value else Decimal("5")
     reward=(Decimal(d.amount)*referral_percent/Decimal("100")).quantize(Decimal("0.01"))
     parent.balance=Decimal(parent.balance or 0)+reward
     parent.referral_rewards=Decimal(parent.referral_rewards or 0)+reward
     referral_notice=(parent.id,reward,d.id,d.user_id)
  else: d.status="rejected"
  await s.commit(); user_id=d.user_id; amount=d.amount; status=d.status
 await c.message.edit_text(f"Deposit #{dep_id} — {status.upper()} · {amount} BDT")
 try:
  if status=="approved":
   await c.bot.send_message(user_id,f"✅ **ডিপোজিট সফলভাবে যোগ হয়েছে!**\\n\\n👤 **ইউজার আইডি:** {user_id}\\n💰 **যোগ করা হয়েছে: {Decimal(amount):.2f} BDT**\\n\\n📌 **আগের ব্যালেন্স: {previous_balance:.2f} BDT**\\n📌 **বর্তমান ব্যালেন্স: {current_balance:.2f} BDT**\\n━━━━━━━━━━━━━━━━━━\\n🔐 **𝐀𝐝𝐦𝐢𝐧 𝐓𝐫𝐚𝐧𝐬𝐚𝐜𝐭𝐢𝐨𝐧 𝐂𝐨𝐦𝐩𝐥𝐞𝐭𝐞𝐝**",parse_mode="Markdown")
  else:
   await c.bot.send_message(user_id,f"❌ Deposit Rejected\\n🧾 Deposit ID: #{dep_id}\\n💰 Amount: {amount} BDT\\n📩 প্রয়োজনে Support-এ যোগাযোগ করুন।")
 except Exception: pass
 if referral_notice:
  parent_id,reward,approved_dep_id,referred_user_id=referral_notice
  try: await c.bot.send_message(parent_id,f"🎉 Referral Commission Added!\\n👤 আপনার রেফার করা User: {referred_user_id}\\n🧾 Deposit ID: #{approved_dep_id}\\n💸 কমিশন: +{reward:.2f} BDT\\n💰 কমিশন আপনার Balance-এ যোগ হয়েছে।")
  except Exception: pass
 for aid in ADMINS:
  try: await c.bot.send_message(aid,f"{'✅ Deposit Approved' if status=='approved' else '❌ Deposit Rejected'}\\n🧾 Deposit ID: #{dep_id}\\n👤 User: {user_id}\\n💰 Amount: {amount} BDT")
  except Exception: pass
 await c.answer("Done")
async def order_status_action(c:CallbackQuery):
 if c.from_user.id not in ADMINS: return await c.answer("Unauthorized",show_alert=True)
 _,status,raw=c.data.split(":",2); oid=int(raw)
 async with Session() as s:
  o=await s.get(Order,oid)
  if not o: return await c.answer("Order not found",show_alert=True)
  if o.status in ("completed","cancelled"): return await c.answer("Order already closed",show_alert=True)
  if status=="cancelled":
   if o.status not in ("pending_manual","processing","partial"): return await c.answer("Only open orders can be refunded",show_alert=True)
   if o.provider_order_id:
    v=await s.get(Service,o.service_id); server=await s.get(ProviderServer,v.provider_server_id) if v and v.provider_server_id else None
    if server and server.api_url and server.api_key:
     try:
      result=await provider_request(server.api_url,server.api_key,{"action":"cancel","orders":str(o.provider_order_id)})
      accepted=isinstance(result,list) and any(str(x.get("order"))==str(o.provider_order_id) and bool(x.get("cancel")) for x in result if isinstance(x,dict))
      if not accepted: return await c.answer("Provider cancel হয়নি; local order/refund অপরিবর্তিত।",show_alert=True)
     except Exception as e: return await c.answer("Provider cancel failed: "+str(e)[:150],show_alert=True)
   u=await s.get(User,o.user_id)
   if u: u.balance=Decimal(u.balance or 0)+Decimal(o.total or 0)
   o.status="cancelled"
  elif status in ("processing","completed"): o.status=status
  else: return await c.answer("Invalid status",show_alert=True)
  await s.commit(); uid=o.user_id
 await c.message.edit_reply_markup(reply_markup=None)
 try: await c.bot.send_message(uid,f" Order #{oid} status updated: {status.upper()}"+("\nAmount refunded to your balance." if status=="cancelled" else ""))
 except Exception: pass
 await c.answer("Order status updated")
async def admin_action(c:CallbackQuery,state:FSMContext):
 if c.from_user.id not in ADMINS: return await c.answer("Unauthorized",show_alert=True)
 a=c.data.split(":")[1]
 if a=="broadcast":
  await state.set_state(Steps.broadcast)
  await c.message.answer("📢 Broadcast message লিখুন। এটি Preview দেখাবে; Confirm না করা পর্যন্ত কাউকে পাঠানো হবে না।")
 elif a=="broadcast_send":
  data=await state.get_data(); body=data.get("broadcast_text")
  if not body or await state.get_state()!=Steps.broadcast_confirm.state:
   await state.clear(); await c.answer("Broadcast draft পাওয়া যায়নি। আবার শুরু করুন।",show_alert=True); return
  await state.clear()
  await c.answer("Broadcast started")
  asyncio.create_task(run_broadcast(c.bot,c.from_user.id,body),name="admin-broadcast")
  await c.message.answer("📢 Broadcast background-এ শুরু হয়েছে। শেষ হলে এখানে delivery report আসবে।")
  return
 elif a=="broadcast_cancel":
  await state.clear()
  await c.answer("Cancelled")
  await c.message.answer("Broadcast বাতিল করা হয়েছে।")
  return
 if a=="referral":
  async with Session() as s:
   setting=await s.get(SystemSetting,"referral_percent")
   current=Decimal(setting.value) if setting and setting.value else Decimal("5")
  await state.set_state(Steps.referral_percent)
  await c.message.answer(f"বর্তমান Referral Bonus: {current}%\nনতুন percentage লিখুন (0–100)। উদাহরণ: 7.5")
 elif a=="orders":
  async with Session() as s: xs=(await s.scalars(select(Order).where(Order.status.in_(["pending_manual","processing"])).order_by(Order.id))).all()
  if not xs: await c.message.answer(" No open orders.")
  for o in xs:
   async with Session() as s: v=await s.get(Service,o.service_id)
   await c.message.answer(f" Order #{o.id}\nProvider Website Order ID: {o.provider_order_id or "Not submitted"}\nUser: {o.user_id}\nService: {v.name if v else o.service_id}\nQuantity: {o.quantity}\nCost: {o.total} BDT\nStatus: {o.status}\nTarget: {o.target}",reply_markup=inline([[(" Processing",f"orderstatus:processing:{o.id}")],[(" Completed",f"orderstatus:completed:{o.id}")],[("↩ Cancel + Refund",f"orderstatus:cancelled:{o.id}")]]))
 elif a=="deposits":
  async with Session() as s: xs=(await s.scalars(select(Deposit).where(Deposit.status=="pending_review").order_by(Deposit.id))).all()
  if not xs: await c.message.answer(" No pending deposits.")
  for d in xs:
   async with Session() as s: ck=await s.scalar(select(DepositCheckout).where(DepositCheckout.deposit_id==d.id))
   trx=ck.trx_id if ck else "not provided"
   sender=ck.sender_phone if ck and ck.sender_phone else "not provided"
   payment_type=ck.payment_type.replace("_"," ").title() if ck and ck.payment_type else "not provided"
   await c.message.answer(f" Pending Deposit #{d.id}\nUser: {d.user_id}\nAmount: {d.amount} BDT\nMethod: {d.method} · {payment_type}\nSender: {sender}\nTrxID: {trx}",reply_markup=inline([[(' Approve',f'dapprove:{d.id}'),(' Reject',f'dreject:{d.id}')]]))
 elif a=="provider":
  async with Session() as s: x=await s.scalar(select(ProviderServer).where(ProviderServer.name=="SMMRX"))
  await state.set_state(Steps.provider_url); await c.message.answer("SMMRX API URL দিন (HTTPS)।\nবর্তমান: "+(x.api_url if x and x.api_url else "Not set"))
 elif a=="sync":
  results=await sync_all_provider_catalogs()
  if not results: await c.message.answer("কোনো active provider configured নেই।")
  else:
   lines=["Provider catalog sync result:"]
   for name,count,cats,error in results:
    lines.append(f"{provider_display_name(name)}: "+(f"{count} services / {cats} categories" if not error else "FAILED — "+error))
   await c.message.answer("\n".join(lines))
 elif a=="markup": await state.set_state(Steps.provider_markup); await c.message.answer("প্রতি 1K-তে অতিরিক্ত BDT লিখুন। Default 2")
 elif a=="addserver": await state.set_state(Steps.add_server); await c.message.answer("নতুন Server name লিখুন।")
 elif a=="servers":
  async with Session() as s: xs=(await s.scalars(select(ProviderServer).order_by(ProviderServer.id))).all()
  if not xs: await c.message.answer("এখনো কোনো Provider Server যোগ করা হয়নি। Admin Panel থেকে Add Server চাপুন।")
  for x in xs:
   configured=bool(x.api_url and x.api_key)
   await c.message.answer(f"Server #{x.id}\nName: {provider_display_name(x.name)}\nAPI: {'Configured' if configured else 'Not configured yet'}\nStatus: {'ON' if x.active else 'OFF'}")
 elif a=="addcat": await state.set_state(Steps.category); await c.message.answer("Send category name.")
 elif a=="addsvc":
  async with Session() as s: cats=(await s.scalars(select(Category).order_by(Category.id))).all()
  if not cats: await c.message.answer("আগে একটি Category তৈরি করুন।")
  else: await c.message.answer("যে Category-তে Service যোগ করবেন সেটি নির্বাচন করুন:",reply_markup=inline([[(f"{x.name} (ID: {x.id})",f"svcaddcat:{x.id}")] for x in cats]))
 elif a=="cats":
  async with Session() as s: xs=(await s.scalars(select(Category).order_by(Category.id))).all()
  if not xs: await c.message.answer("No categories.")
  for x in xs: await c.message.answer(f" {x.name} · ID {x.id} · {'ON' if x.active else 'OFF'}",reply_markup=inline([[(' Turn OFF' if x.active else ' Turn ON',f"adm:cattoggle:{x.id}")]]))
 elif a=="svcs":
  async with Session() as s: xs=(await s.execute(select(Service,Category.name).join(Category).order_by(Service.id))).all()
  if not xs: await c.message.answer("No services.")
  for v,cat in xs: await c.message.answer(f" {cat} / {v.name}\nID: {v.id} · Price: {v.price_per_1000} · {'ON' if v.active else 'OFF'}",reply_markup=inline([[(' Edit Name',f"adm:svcname:{v.id}"),(' Edit Price',f"adm:svcprice:{v.id}")],[(' Turn OFF' if v.active else ' Turn ON',f"adm:svctoggle:{v.id}")]]))
 elif a=="cattoggle":
  cid=int(c.data.split(":",2)[2])
  async with Session() as s:
   x=await s.get(Category,cid)
   if not x: await c.answer("Category not found",show_alert=True); return
   x.active=not x.active; active=x.active; await s.commit()
  await c.answer("Category "+("ON" if active else "OFF"))
  await c.message.answer(f"Category {cid} is now {'ON' if active else 'OFF'}.")
 elif a=="svctoggle":
  sid=int(c.data.split(":",2)[2])
  async with Session() as s:
   x=await s.get(Service,sid)
   if not x: await c.answer("Service not found",show_alert=True); return
   x.active=not x.active; active=x.active; await s.commit()
  await c.answer("Service "+("ON" if active else "OFF"))
  await c.message.answer(f"Service {sid} is now {'ON' if active else 'OFF'}.")
 elif a in ("svcname","svcprice"):
  # Acknowledge the inline button immediately so Telegram does not keep spinning.
  await c.answer()
  sid=int(c.data.split(":",2)[2]); await state.update_data(edit_service_id=sid)
  if a=="svcname": await state.set_state(Steps.edit_service_name); await c.message.answer("নতুন Service Name লিখুন।")
  else: await state.set_state(Steps.edit_service_price); await c.message.answer("নতুন Price লিখুন (প্রতি 1K / fixed package price)।")
  return
 elif a=="delcat": await state.set_state(Steps.deletecat); await c.message.answer("Send category ID to delete.")
 elif a=="mindeposit":
  async with Session() as s: current=await get_min_deposit(s)
  await state.set_state(Steps.min_deposit)
  await c.message.answer(f"বর্তমান Minimum Deposit: {current:.2f} BDT\\nনতুন Minimum Deposit amount লিখুন। উদাহরণ: 150")
 elif a=="editdeposit":
  async with Session() as s:
   minimum=await get_min_deposit(s); configs=(await s.scalars(select(PaymentConfig).order_by(PaymentConfig.id))).all()
  rows=[[(f" Minimum: {minimum:.2f} BDT","adm:mindeposit")]]
  for x in configs: rows.append([(f"{'' if x.active else ''} {x.display_name or x.method} — {'ON' if x.active else 'OFF'}","adm:pm_toggle:"+x.method),(f" Number: {x.number or 'Not set'}","adm:pm_number:"+x.method)])
  rows.append([(" Add Payment Method","adm:pm_add")])
  await c.message.answer(" <b>Edit Deposit Settings</b>\\nMinimum Deposit, payment methods ও receiving number এখান থেকে পরিবর্তন করুন।",parse_mode="HTML",reply_markup=inline(rows))
 elif a=="pm_toggle":
  method=c.data.split(":",2)[2]
  async with Session() as s:
   x=await s.scalar(select(PaymentConfig).where(PaymentConfig.method==method))
   if not x: await c.answer("Method not found",show_alert=True); return
   if not x.active and not x.number: await c.answer("আগে receiving number সেট করুন",show_alert=True); return
   x.active=not x.active; active=x.active; await s.commit()
  await c.answer("Payment method "+("ON" if active else "OFF"))
  async with Session() as s: minimum=await get_min_deposit(s); configs=(await s.scalars(select(PaymentConfig).order_by(PaymentConfig.id))).all()
  rows=[[(f" Minimum: {minimum:.2f} BDT","adm:mindeposit")]]
  for x in configs: rows.append([(f"{'' if x.active else ''} {x.display_name or x.method} — {'ON' if x.active else 'OFF'}","adm:pm_toggle:"+x.method),(f" Number: {x.number or 'Not set'}","adm:pm_number:"+x.method)])
  rows.append([(" Add Payment Method","adm:pm_add")])
  await c.message.edit_reply_markup(reply_markup=inline(rows))
 elif a=="pm_number":
  method=c.data.split(":",2)[2]
  async with Session() as s: x=await s.scalar(select(PaymentConfig).where(PaymentConfig.method==method))
  if not x: await c.answer("Method not found",show_alert=True); return
  await state.update_data(payment_method=method); await state.set_state(Steps.payment_number)
  await c.message.answer(f"{x.display_name or method} এর নতুন receiving number লিখুন।")
 elif a=="pm_add":
  await state.set_state(Steps.payment_method)
  await c.message.answer("নতুন payment method-এর নাম লিখুন। উদাহরণ: Rocket")
 await c.answer()
async def provider_url_input(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 url=(m.text or "").strip().rstrip("/"); u=urlparse(url)
 if u.scheme!="https" or not u.netloc: return await m.answer("Valid HTTPS API URL দিন।")
 await state.update_data(provider_api_url=url); await state.set_state(Steps.provider_key)
 await m.answer("নতুন SMMRX API Key পাঠান।")
async def provider_key_input(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 key=(m.text or "").strip(); data=await state.get_data(); url=data.get("provider_api_url")
 if not key: return await m.answer("API Key খালি হতে পারবে না।")
 try:
  result=await provider_request(url,key,{"action":"balance"})
  if not isinstance(result,dict) or "balance" not in result: return await m.answer("API test failed: "+str(result)[:200])
 except Exception as e: return await m.answer("API test failed: "+str(e)[:200])
 async with Session() as s:
  x=await s.scalar(select(ProviderServer).where(ProviderServer.name=="SMMRX"))
  if x is None: x=ProviderServer(name="SMMRX",api_url=url,api_key=key,active=True); s.add(x)
  else: x.api_url=url; x.api_key=key; x.active=True
  await s.commit()
 await state.clear(); await m.answer("SMMRX API connected and verified. Now press Sync Catalog.")
async def provider_markup_input(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try:
  val=Decimal((m.text or "").strip())
  if not val.is_finite() or val<0 or val>100000: raise ValueError()
 except Exception: return await m.answer("সঠিক markup লিখুন, যেমন 2")
 async with Session() as s:
  x=await s.get(SystemSetting,"provider_markup")
  if x is None: s.add(SystemSetting(key="provider_markup",value=str(val)))
  else: x.value=str(val)
  await s.commit()
 await state.clear(); await m.answer(f"Markup set: {val} BDT per 1K. পরের Sync-এ প্রযোজ্য হবে।")
async def referral_percent_input(m:Message,state:FSMContext):
  if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
  try:
   val=Decimal((m.text or "").strip().replace("%",""))
   if not val.is_finite() or val<0 or val>100 or val.as_tuple().exponent < -2: raise ValueError()
  except Exception: return await m.answer("সঠিক percentage লিখুন (0–100), যেমন 5 বা 7.5")
  async with Session() as s:
   setting=await s.get(SystemSetting,"referral_percent")
   if setting is None: s.add(SystemSetting(key="referral_percent",value=str(val)))
   else: setting.value=str(val)
   await s.commit()
  await state.clear()
  await m.answer(f"Referral Bonus আপডেট হয়েছে: {val}%\nএখন থেকে নতুন approved deposit-এ এই হার প্রযোজ্য হবে।")
async def add_provider_server(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 name=(m.text or "").strip()
 if not name or len(name)>100: return await m.answer("Server name 1–100 characters-এর মধ্যে লিখুন।")
 async with Session() as s:
  if await s.scalar(select(ProviderServer).where(func.lower(ProviderServer.name)==name.lower())):
   return await m.answer("এই Server name আগে থেকেই আছে। অন্য নাম দিন।")
  row=ProviderServer(name=name,api_url=None,api_key=None,active=False)
  s.add(row); await s.commit(); await s.refresh(row)
 await state.clear()
 await m.answer(f"Server Profile তৈরি হয়েছে।\nServer ID: {row.id}\nName: {row.name}\nAPI: এখনো Configure করা হয়নি।\nStatus: OFF\n\nAPI URL ও API Key যোগ না করা পর্যন্ত এই Server-এ অর্ডার পাঠানো হবে না।")
async def set_min_deposit(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try:
  value=Decimal((m.text or "").strip())
  if not value.is_finite() or value<1 or value>1000000 or value.as_tuple().exponent < -2: raise ValueError()
 except Exception:
  return await m.answer("সঠিক amount দিন। উদাহরণ: 150")
 async with Session() as s:
  setting=await s.get(SystemSetting,"min_deposit")
  if setting is None: s.add(SystemSetting(key="min_deposit",value=str(value.quantize(Decimal("0.01")))))
  else: setting.value=str(value.quantize(Decimal("0.01")))
  await s.commit()
 await state.clear()
 await m.answer(f" Minimum Deposit আপডেট হয়েছে: {value:.2f} BDT")
async def add_payment_method(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 name=(m.text or "").strip(); slug="".join(ch.lower() for ch in name if ch.isalnum())
 if not name or len(name)>40 or not slug or len(slug)>20: return await m.answer("১–৪০ অক্ষরের বৈধ method name দিন।")
 async with Session() as s:
  exists=await s.scalar(select(PaymentConfig).where(PaymentConfig.method==slug))
  if exists: return await m.answer("এই payment method আগে থেকেই আছে।")
  s.add(PaymentConfig(method=slug,display_name=name,number="",account_name="",active=False)); await s.commit()
 await state.update_data(payment_method=slug); await state.set_state(Steps.payment_number)
 await m.answer(f"{name} যোগ হয়েছে। এখন receiving number লিখুন।")
async def set_payment_number(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 data=await state.get_data(); method=data.get("payment_method")
 number=(m.text or "").strip().replace(" ","").replace("-","")
 if not number or len(number)>40: return await m.answer("সঠিক receiving number লিখুন।")
 async with Session() as s:
  x=await s.scalar(select(PaymentConfig).where(PaymentConfig.method==method))
  if not x: await state.clear(); return await m.answer("Payment method পাওয়া যায়নি।")
  x.number=number; x.active=True; await s.commit()
 await state.clear()
 await m.answer(f" {x.display_name or x.method} receiving number আপডেট হয়েছে এবং method ON করা হয়েছে।")
async def set_min_deposit_command(m:Message):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try:
  value=Decimal(m.text.split(maxsplit=1)[1].strip())
  if not value.is_finite() or value<1 or value>1000000 or value.as_tuple().exponent < -2: raise ValueError()
 except Exception:
  return await m.answer("ব্যবহার: /setmindeposit 150")
 async with Session() as s:
  setting=await s.get(SystemSetting,"min_deposit")
  if setting is None: s.add(SystemSetting(key="min_deposit",value=str(value.quantize(Decimal("0.01")))))
  else: setting.value=str(value.quantize(Decimal("0.01")))
  await s.commit()
 await m.answer(f" Minimum Deposit আপডেট হয়েছে: {value:.2f} BDT")
async def add_category(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 name=(m.text or "").strip()
 if not name or len(name)>120: return await m.answer("Name must be 1–120 characters.")
 async with Session() as s:
  if await s.scalar(select(Category).where(Category.name==name)): return await m.answer("Already exists.")
  s.add(Category(name=name)); await s.commit()
 await state.clear(); await m.answer("Category created.")
async def select_service_category(c:CallbackQuery,state:FSMContext):
 if c.from_user.id not in ADMINS: return await c.answer("Unauthorized",show_alert=True)
 try: cid=int(c.data.split(":",1)[1])
 except Exception: return await c.answer("Invalid category",show_alert=True)
 async with Session() as s: cat=await s.get(Category,cid)
 if not cat: return await c.answer("Category not found",show_alert=True)
 await state.update_data(new_service_category_id=cid)
 await state.set_state(Steps.service_name)
 await c.message.answer(f" Category: {cat.name}\nএখন Service Name লিখুন।")
 await c.answer()
async def service_name(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 name=(m.text or "").strip()
 if not name or len(name)>160: return await m.answer("Service name 1–160 অক্ষরের মধ্যে লিখুন।")
 await state.update_data(new_service_name=name)
 await state.set_state(Steps.service_price)
 await m.answer(f"Service: {name}\nএখন Price লিখুন। উদাহরণ: 8 বা 8.50")
async def service_price(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try:
  price=Decimal((m.text or "").strip())
  if not price.is_finite() or price<0: raise ValueError()
 except Exception: return await m.answer("সঠিক Price লিখুন। উদাহরণ: 8 বা 8.50")
 data=await state.get_data(); cid=data.get("new_service_category_id"); name=data.get("new_service_name")
 async with Session() as s:
  cat=await s.get(Category,cid)
  if not cat: await state.clear(); return await m.answer("Category পাওয়া যায়নি। আবার চেষ্টা করুন।")
  is_telegram="telegram" in cat.name.lower()
  row=Service(category_id=cid,name=name,price_per_1000=price,min_quantity=100,max_quantity=500000 if is_telegram else 100000)
  s.add(row); await s.commit(); await s.refresh(row)
 await state.clear()
 await m.answer(f" Service Added\n Category: {cat.name}\n Name: {name}\n Price: {price} BDT / 1K\n Service ID: {row.id}")
async def edit_service_name(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 name=(m.text or "").strip()
 if not name or len(name)>160: return await m.answer("নাম 1–160 অক্ষরের মধ্যে লিখুন।")
 data=await state.get_data(); sid=data.get("edit_service_id")
 async with Session() as s:
  row=await s.get(Service,sid)
  if not row: await state.clear(); return await m.answer("Service পাওয়া যায়নি।")
  row.name=name; await s.commit()
 await state.clear(); await m.answer(f" Service name আপডেট হয়েছে: {name}")
async def edit_service_price(m:Message,state:FSMContext):
 if m.from_user.id not in ADMINS: return await m.answer("Unauthorized.")
 try:
  price=Decimal((m.text or "").strip())
  if not price.is_finite() or price<0: raise ValueError()
 except Exception: return await m.answer("সঠিক Price লিখুন। উদাহরণ: 8 বা 8.50")
 data=await state.get_data(); sid=data.get("edit_service_id")
 async with Session() as s:
  row=await s.get(Service,sid)
  if not row: await state.clear(); return await m.answer("Service পাওয়া যায়নি।")
  row.price_per_1000=price; pricing=row.pricing_type; await s.commit()
 await state.clear(); await m.answer(f" Price আপডেট হয়েছে: {price} BDT "+("fixed package" if pricing=="fixed" else "per 1K"))
async def add_service(m:Message,state:FSMContext):
 try:
  parts=[x.strip() for x in m.text.split("|")]
  if len(parts) not in (3,5): raise ValueError()
  cid=int(parts[0]); name=parts[1]; price=Decimal(parts[2])
  min_q=int(parts[3]) if len(parts)==5 else 100
  max_q=int(parts[4]) if len(parts)==5 else 100000
  if not name or len(name)>160 or not price.is_finite() or price<0 or min_q<1 or max_q<min_q or max_q>10000000: raise ValueError()
 except Exception: return await m.answer("Format: category_id | service name | price_per_1000 | min_quantity | max_quantity")
 async with Session() as s:
  cat=await s.get(Category,cid)
  if not cat: return await m.answer("Category not found.")
  if "telegram" in cat.name.lower() and len(parts)==3: min_q,max_q=100,500000
  s.add(Service(category_id=cid,name=name,price_per_1000=price,min_quantity=min_q,max_quantity=max_q)); await s.commit()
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
  x.price_per_1000=p; pricing_type=x.pricing_type; await s.commit()
 await m.answer("Fixed package price updated." if pricing_type=="fixed" else "Price updated (per 1,000 units).")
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
  await m.answer(f" Customer Support\n━━━━━━━━━━━━━━━━━━━━\nPayment, order বা account সংক্রান্ত সমস্যায় Support Team-এর সাথে যোগাযোগ করুন।\n\n @{SUPPORT}",reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Open Support Chat",url=f"https://t.me/{SUPPORT}",style="primary")]]))
 else:
  await m.answer("Support contact not configured.")
async def refer(m:Message,bot:Bot):
 me=await bot.get_me()
 async with Session() as s:
  u=await s.get(User,m.from_user.id)
  if u is None:
   u=await ensure_user(s,m.from_user); await s.commit()
  count=await s.scalar(select(func.count()).select_from(User).where(User.referred_by==m.from_user.id))
  rewards=Decimal(u.referral_rewards or 0)
  setting=await s.get(SystemSetting,"referral_percent")
  referral_percent=Decimal(setting.value) if setting and setting.value else Decimal("5")
 link=f"https://t.me/{me.username}?start={m.from_user.id}"
 await m.answer(f" <b>REFER & EARN</b>\n━━━━━━━━━━━━━━━━━━━━\n Reward: <b>{referral_percent}%</b> of each referred user's verified successful deposit.\n Total Referrals: <b>{count or 0}</b>\n Total Referral Rewards: <b>{rewards:.2f} BDT</b>\n Referral Auto-Credit: <b>ON</b>\n\nYour referral link:\n<code>{link}</code>\n\nReferral reward is credited only after Admin approves the referred user's deposit.",parse_mode="HTML")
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
async def provider_status_poller(bot):
 while True:
  try:
   async with Session() as s:
    pending=(await s.scalars(select(Order).where(Order.provider_order_id.is_not(None),Order.status.in_(["processing","pending","in progress"])).order_by(Order.id).limit(100))).all()
    snapshots=[]
    for o in pending:
     svc=await s.get(Service,o.service_id)
     server=await s.get(ProviderServer,svc.provider_server_id) if svc and svc.provider_server_id else None
     if server and server.active and server.api_url and server.api_key:
      snapshots.append((o.id,o.user_id,o.provider_order_id,server.api_url,server.api_key))
   for oid,uid,external_id,url,key in snapshots:
    try:
     result=await provider_request(url,key,{"action":"status","order":external_id})
     if not isinstance(result,dict) or not result.get("status"): continue
     raw=str(result["status"]).strip().lower()
     new_status=None
     if raw in ("completed","complete"): new_status="completed"
     elif raw in ("canceled","cancelled","refunded","rejected","failed"): new_status="cancelled"
     elif raw in ("partial",): new_status="partial"
     elif raw in ("pending","processing","in progress","inprogress"): new_status="processing"
     if not new_status: continue
     notify=None; refund=Decimal("0")
     async with Session() as s:
      row=await s.get(Order,oid)
      if not row or row.status in ("completed","cancelled"): continue
      if new_status=="cancelled":
       user=await s.get(User,row.user_id)
       refund=Decimal(row.total or 0)
       if user: user.balance=Decimal(user.balance or 0)+refund
      if row.status!=new_status:
       row.status=new_status
       notify=(row.user_id,row.id,new_status,refund)
       await s.commit()
     if notify:
      who,local_id,status,amount=notify
      message=f"Order #{local_id} update: {status.upper()}."
      if status=="cancelled": message+=f"\nProvider থেকে cancel হওয়ায় {amount:.2f} BDT balance-এ ফেরত দেওয়া হয়েছে।"
      elif status=="completed": message+="\nআপনার অর্ডার সম্পন্ন হয়েছে।"
      elif status=="partial": message+="\nProvider আংশিক সম্পন্ন দেখিয়েছে।"
      try: await bot.send_message(who,message)
      except Exception: pass
    except Exception as e: log.warning("Provider status check failed for local order %s: %s",oid,str(e)[:200])
  except Exception as e: log.exception("Provider status poller loop failed: %s",e)
  await asyncio.sleep(60)
async def main():
 global engine,Session,TOKEN
 if not DB: raise RuntimeError("DATABASE_URL missing")
 engine=create_async_engine(DB,pool_pre_ping=True)
 Session=async_sessionmaker(engine,expire_on_commit=False)
 async with engine.begin() as c:
  await c.run_sync(Base.metadata.create_all)
  # Safe additive migrations for databases created by earlier bot versions.
  await c.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS referral_rewards NUMERIC(14,2) NOT NULL DEFAULT 0"))
  await c.execute(text("ALTER TABLE services ADD COLUMN IF NOT EXISTS min_quantity INTEGER NOT NULL DEFAULT 100"))
  await c.execute(text("ALTER TABLE services ADD COLUMN IF NOT EXISTS max_quantity INTEGER NOT NULL DEFAULT 100000"))
  await c.execute(text("ALTER TABLE categories ADD COLUMN IF NOT EXISTS kind VARCHAR(24) NOT NULL DEFAULT 'smm'"))
  await c.execute(text("ALTER TABLE services ADD COLUMN IF NOT EXISTS pricing_type VARCHAR(20) NOT NULL DEFAULT 'per_1000'"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS payment_type VARCHAR(20)"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_rate NUMERIC(14,6)"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_usdt_amount NUMERIC(24,8)"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_wallet_address VARCHAR(64)"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_quote_block BIGINT"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_quoted_at TIMESTAMPTZ"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_expires_at TIMESTAMPTZ"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_requested_bdt NUMERIC(14,2)"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_received_usdt NUMERIC(24,8)"))
  await c.execute(text("ALTER TABLE deposit_checkouts ADD COLUMN IF NOT EXISTS crypto_proof_image TEXT"))
  await c.execute(text("ALTER TABLE payment_configs ADD COLUMN IF NOT EXISTS display_name VARCHAR(40) NOT NULL DEFAULT ''"))
  await c.execute(text("ALTER TABLE services ADD COLUMN IF NOT EXISTS provider_service_id VARCHAR(80)"))
  await c.execute(text("ALTER TABLE services ADD COLUMN IF NOT EXISTS provider_type VARCHAR(80) NOT NULL DEFAULT 'Default'"))
  await c.execute(text("ALTER TABLE services ADD COLUMN IF NOT EXISTS provider_server_id INTEGER REFERENCES provider_servers(id)"))
  await c.execute(text("ALTER TABLE orders ADD COLUMN IF NOT EXISTS provider_order_id VARCHAR(80)"))
 try:
  await configure_smmrx_from_env()
 except Exception as e:
  log.warning("SMMRX environment configuration failed: %s",str(e)[:160])
 try:
  await configure_smmzom_from_env()
 except Exception as e:
  log.warning("Smmzom environment configuration failed: %s",str(e)[:160])
 initial_sync=await sync_all_provider_catalogs()
 for provider_name,count,cats,error in initial_sync:
  if error: log.warning("Initial %s catalog sync failed: %s",provider_name,error)
  else: log.info("Initial %s catalog sync: %s services in %s categories",provider_name,count,cats)
 if not TOKEN:
  log.warning("BOT_TOKEN not set. Waiting for token to be added in Render Environment.")
  while not os.getenv("BOT_TOKEN","").strip(): await asyncio.sleep(30)
  TOKEN=os.getenv("BOT_TOKEN","").strip()
 bot=Bot(TOKEN); dp=Dispatcher()
 dp.message.outer_middleware(MandatoryJoinMiddleware())
 dp.callback_query.outer_middleware(MandatoryJoinMiddleware())
 dp.message.register(start,CommandStart()); dp.message.register(cancel,Command("cancel"))
 dp.message.register(broadcast_draft,Steps.broadcast)
 dp.message.register(rename_category,Command("renamecat")); dp.message.register(rename_service,Command("renameservice"))
 dp.message.register(set_price,Command("setprice")); dp.message.register(set_min_deposit_command,Command("setmindeposit")); dp.message.register(add_payment_method,Steps.payment_method); dp.message.register(set_payment_number,Steps.payment_number); dp.message.register(toggle_service,Command("toggleservice"))
 dp.message.register(delete_service,Command("deleteservice"))
 dp.message.register(services,F.text.in_({"Service"," NEW ORDER","🛒 NEW ORDER"})); dp.message.register(order_category_text,Steps.order_category); dp.message.register(order_service_text,Steps.order_service); dp.message.register(account,F.text.in_({"My Account"," MONEY","💸 MONEY"}))
 dp.message.register(deposit_start,F.text.in_({"Deposit"," DEPOSIT","💰 DEPOSIT"})); dp.message.register(balance,F.text=="Balance")
 dp.message.register(support,F.text.in_({"Support"," SUPPORT","🎧 SUPPORT"})); dp.message.register(refer,F.text.in_({"Refer"," REFER & EARN","🧬 REFER & EARN"}))
 dp.message.register(orders,F.text.in_({"My Order"," MY ORDER","📦 MY ORDER"})); dp.message.register(price_info,F.text.in_({" PRICE & INFO","🔔 PRICE & INFO"})); dp.message.register(admin,F.text.in_({"Admin Panel","📌 Admin Panel"}))
 dp.callback_query.register(check_join,F.data=="join:check"); dp.callback_query.register(category,F.data.startswith("cat:") | F.data.startswith("group:")); dp.callback_query.register(choose_service,F.data.startswith("svc:"))
 dp.callback_query.register(admin_action,F.data.startswith("adm:")); dp.callback_query.register(select_service_category,F.data.startswith("svcaddcat:")); dp.callback_query.register(deposit_review,F.data.startswith("dapprove:") | F.data.startswith("dreject:")); dp.callback_query.register(order_confirm,F.data=="order:confirm"); dp.callback_query.register(order_back,F.data=="order:back"); dp.callback_query.register(order_cancel,F.data=="order:cancel"); dp.callback_query.register(order_status_action,F.data.startswith("orderstatus:")); dp.callback_query.register(history_page,F.data.startswith("history:"))
 dp.message.register(quantity,Steps.qty); dp.message.register(target,Steps.target); dp.message.register(provider_extra_input,Steps.provider_extra); dp.message.register(deposit_amount,Steps.deposit)
 dp.message.register(add_category,Steps.category); dp.message.register(add_provider_server,Steps.add_server); dp.message.register(provider_url_input,Steps.provider_url); dp.message.register(provider_key_input,Steps.provider_key); dp.message.register(provider_markup_input,Steps.provider_markup); dp.message.register(referral_percent_input,Steps.referral_percent); dp.message.register(service_name,Steps.service_name); dp.message.register(service_price,Steps.service_price); dp.message.register(edit_service_name,Steps.edit_service_name); dp.message.register(edit_service_price,Steps.edit_service_price); dp.message.register(add_service,Steps.service); dp.message.register(delete_category,Steps.deletecat); dp.message.register(set_min_deposit,Steps.min_deposit); dp.message.register(add_payment_method,Steps.payment_method); dp.message.register(set_payment_number,Steps.payment_number)
 dp.message.register(broadcast_draft,Steps.broadcast_confirm)
 dp.message.register(back_to_main,F.text.func(lambda value: normalize_button_text(value)=="⬅️ BACK"))
 import uvicorn
 from fastapi import Request, HTTPException
 from webapp import app as website_app, crypto_deposit_poller

 # Use Telegram webhooks (like the Gmail Farmer bot) instead of long polling.
 # Render provides RENDER_EXTERNAL_URL automatically for deployed web services.
 webhook_base=(os.getenv("PUBLIC_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
 if not webhook_base:
  raise RuntimeError("PUBLIC_BASE_URL or RENDER_EXTERNAL_URL is required for Telegram webhook mode")
 webhook_secret=os.getenv("TELEGRAM_WEBHOOK_SECRET","").strip() or hashlib.sha256(("sm-smm-booster-webhook:" + TOKEN).encode()).hexdigest()

 async def telegram_webhook(request:Request):
  supplied=request.headers.get("X-Telegram-Bot-Api-Secret-Token","")
  if not secrets.compare_digest(supplied,webhook_secret):
   raise HTTPException(status_code=403,detail="Invalid webhook secret")
  try:
   payload=await request.json()
   update=Update.model_validate(payload,context={"bot":bot})
   await dp.feed_update(bot,update)
  except HTTPException:
   raise
  except Exception:
   log.exception("Telegram webhook update processing failed")
   raise HTTPException(status_code=500,detail="Update processing failed")
  return {"ok":True}

 website_app.add_api_route("/telegram/webhook",telegram_webhook,methods=["POST"],include_in_schema=False)
 config=uvicorn.Config(website_app,host="0.0.0.0",port=int(os.getenv("PORT","10000")),log_level="info")
 server=uvicorn.Server(config)
 web_task=asyncio.create_task(server.serve(),name="website")
 status_task=asyncio.create_task(provider_status_poller(bot),name="provider-status-poller")
 catalog_task=asyncio.create_task(provider_catalog_poller(),name="provider-catalog-poller")
 crypto_task=asyncio.create_task(crypto_deposit_poller(bot),name="usdt-bep20-verifier")
 try:
  # Wait until FastAPI is ready before Telegram starts delivering updates.
  while not server.started and not web_task.done():
   await asyncio.sleep(0.05)
  if web_task.done():
   await web_task
   raise RuntimeError("Web server stopped before startup completed")
  webhook_url=f"{webhook_base}/telegram/webhook"
  await bot.set_webhook(
   url=webhook_url,
   secret_token=webhook_secret,
   allowed_updates=dp.resolve_used_update_types(),
   drop_pending_updates=False,
  )
  log.info("Telegram webhook active for @%s at %s", (await bot.get_me()).username, webhook_url)
  await web_task
 finally:
  status_task.cancel()
  catalog_task.cancel()
  crypto_task.cancel()
  server.should_exit=True
  await asyncio.gather(status_task,catalog_task,crypto_task,return_exceptions=True)
  if not web_task.done():
   await web_task
  await bot.session.close(); await engine.dispose()
if __name__=="__main__": asyncio.run(main())