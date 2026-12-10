import os
import uuid
from datetime import datetime

from sqlalchemy import String, Integer, BigInteger, DateTime, Boolean, Text, text, event, inspect
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from config import DATABASE_URL, IS_SQLITE

is_pooler = False
if IS_SQLITE:
    # O'z kompyuteringizda: oddiy fayl bazasi (voxlink.db). Hech qanday server kerak emas.
    engine = create_async_engine(DATABASE_URL, echo=False, connect_args={"timeout": 30})

    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")   # bir vaqtda o'qish/yozish kamroq "database is locked" beradi
        cur.close()
else:
    # Kichik hosting / Neon (bepul) uchun: ulanishlar soni kam, o'lik ulanishlar avtomatik yangilanadi.
    # (Neon bepul bazasi bo'sh turganda uxlaydi — pool_pre_ping keyingi so'rovda uni uyg'otadi.)
    _url = make_url(DATABASE_URL)
    _connect_args = {"timeout": 20}   # ulanib bo'lmasa 60 soniya emas, 20 soniyada xato bersin

    # Neon "-pooler" manzili (PgBouncer, transaction rejimi) va shunga o'xshash poolerlar (Supabase va h.k.):
    # ular "prepared statement" larni ulanishlar orasida yo'qotadi -> parallel so'rovlarda
    # `prepared statement "__asyncpg_stmt_N__" does not exist` xatosi chiqadi. Shuning uchun bunday manzillarda
    # prepared statement keshi o'chiriladi va nomlari noyob qilinadi. Majburan yoqish: PGBOUNCER=1.
    is_pooler = "pooler" in (_url.host or "") or os.getenv("PGBOUNCER", "") == "1"
    if is_pooler:
        _url = _url.update_query_dict({"prepared_statement_cache_size": "0"})
        _connect_args.update({
            "statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid.uuid4()}__",
        })
    engine = create_async_engine(
        _url,
        echo=False,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
        pool_recycle=240,
        connect_args=_connect_args,
    )
async_session = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    full_name: Mapped[str] = mapped_column(String(200))
    lang: Mapped[str] = mapped_column(String(5), default="uz")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class SearchLog(Base):
    """Foydalanuvchi harakatlari logi (qidiruv / yuklash / aniqlash) — faol foydalanuvchilarni hisoblash uchun."""
    __tablename__ = "search_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    query: Mapped[str] = mapped_column(String(300))
    media_type: Mapped[str] = mapped_column(String(10), default="music")  # music / download / recognize / lyrics
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class SentFile(Base):
    """Telegram'ga bir marta yuborilgan fayllar keshi (file_id) — qayta yuklamaslik uchun (trafik tejaladi)."""
    __tablename__ = "sent_files"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    file_id: Mapped[str] = mapped_column(String(400))
    title: Mapped[str] = mapped_column(String(300), default="")
    hits: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Job(Base):
    """Davom etayotgan og'ir ish (audio/video yuklash). Server qayta ishga tushsa, yarim qolgan ish shu yerdan tiklanadi."""
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    lang: Mapped[str] = mapped_column(String(5), default="uz")
    kind: Mapped[str] = mapped_column(String(10))                      # audio / video
    url: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(12), default="running", index=True)   # running / done / failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    heartbeat: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)    # ish tirikligi belgisi (har ~20 s)
    msg_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)             # foydalanuvchiga ko'rsatilgan progress xabari (tiklashda tozalanadi)


class WaitMedia(Base):
    """Kutish paytida ko'rsatiladigan stiker/GIF (admin qo'shadi)."""
    __tablename__ = "wait_media"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(10))                      # sticker / animation
    file_id: Mapped[str] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Complaint(Base):
    """Foydalanuvchi shikoyatlari (to'liq matni bilan). Adminlarga yuboriladi, javob holati shu yerda."""
    __tablename__ = "complaints"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    full_name: Mapped[str] = mapped_column(String(200))
    lang: Mapped[str] = mapped_column(String(5), default="uz")
    kind: Mapped[str] = mapped_column(String(12), default="text")       # text / photo / video / voice / document ...
    body: Mapped[str] = mapped_column(Text, default="")                 # to'liq matn yoki izoh
    status: Mapped[str] = mapped_column(String(10), default="new", index=True)   # new / answered / closed
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    answered_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Runtime(Base):
    """Bot "qora qutisi": oxirgi ishlash holati. Server qayta ishga tushganda oldingi nusxa nega to'xtaganini aniqlash uchun."""
    __tablename__ = "runtime_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    boot_id: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    mem_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mem_peak_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mem_limit_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lag_ms: Mapped[int] = mapped_column(Integer, default=0)             # event loop eng katta kechikishi (qotib qolish belgisi)
    health_last: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    jobs_active: Mapped[str] = mapped_column(String(300), default="")
    graceful: Mapped[bool] = mapped_column(Boolean, default=False)      # True — to'xtatish signali (SIGTERM) bilan toza to'xtagan
    note: Mapped[str] = mapped_column(String(300), default="")


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Oldingi versiyada yaratilgan 'jobs' jadvaliga yangi ustunni xavfsiz qo'shamiz
        job_cols = await conn.run_sync(lambda c: {col["name"] for col in inspect(c).get_columns("jobs")})
        if "msg_id" not in job_cols:
            await conn.execute(text("ALTER TABLE jobs ADD COLUMN msg_id BIGINT"))
        if IS_SQLITE:
            return
        # Agar bazada ESKI (katta bot) "users" jadvali bo'lsa: u yerdagi endi ishlatilmaydigan
        # NOT NULL ustunlar (balance, xp, is_premium va h.k.) yangi foydalanuvchi qo'shishni to'sib qo'ymasligi uchun
        # ularni NULL qabul qiladigan qilamiz. Ma'lumotlar o'chirilmaydi. Faqat HAQIQATDA mavjud ustunlarga tegiladi
        # (mavjud bo'lmagan ustunga ALTER qilish PostgreSQL tranzaksiyasini buzib, jadvallar yaratilishini bekor qiladi).
        keep = {c.name for c in User.__table__.columns}
        res = await conn.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'users' "
            "AND is_nullable = 'NO' AND column_default IS NULL"
        ))
        for (col,) in res.all():
            if col not in keep:
                await conn.execute(text(f'ALTER TABLE users ALTER COLUMN "{col}" DROP NOT NULL'))
