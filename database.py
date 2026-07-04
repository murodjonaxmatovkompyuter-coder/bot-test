import aiosqlite

DB_NAME = "bot_db.sqlite"

async def init_db():
    # Bazani yaratamiz yoki unga ulanamiz
    async with aiosqlite.connect(DB_NAME) as db:
        # Foydalanuvchilar jadvali
        await db.execute('''CREATE TABLE IF NOT EXISTS users (
                            tg_id INTEGER PRIMARY KEY,
                            ism_familiya TEXT)''')
        # Testlar jadvali
        await db.execute('''CREATE TABLE IF NOT EXISTS tests (
                            test_kod TEXT PRIMARY KEY,
                            kalitlar TEXT)''')
        # Natijalar jadvali
        await db.execute('''CREATE TABLE IF NOT EXISTS results (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            tg_id INTEGER,
                            test_kod TEXT,
                            ism_familiya TEXT,
                            ball INTEGER)''')
        await db.commit()

# --- FOYDALANUVCHILAR UCHUN ---
async def add_user(tg_id, ism_familiya):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT OR IGNORE INTO users (tg_id, ism_familiya) VALUES (?, ?)", (tg_id, ism_familiya))
        await db.commit()

async def get_user(tg_id):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT ism_familiya FROM users WHERE tg_id = ?", (tg_id,)) as cursor:
            return await cursor.fetchone()

async def get_all_users_count():
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cursor:
            result = await cursor.fetchone()
            return result[0] if result else 0

# --- TESTLAR UCHUN ---
async def add_test(test_kod, kalitlar):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("REPLACE INTO tests (test_kod, kalitlar) VALUES (?, ?)", (test_kod, kalitlar))
        await db.commit()

async def get_test(test_kod):
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute("SELECT kalitlar FROM tests WHERE test_kod = ?", (test_kod,)) as cursor:
            return await cursor.fetchone()

async def delete_test(test_kod):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM tests WHERE test_kod = ?", (test_kod,))
        await db.execute("DELETE FROM results WHERE test_kod = ?", (test_kod,)) # Natijalarni ham o'chiramiz
        await db.commit()

# --- NATIJALAR UCHUN ---
async def add_result(tg_id, test_kod, ism_familiya, ball):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT INTO results (tg_id, test_kod, ism_familiya, ball) VALUES (?, ?, ?, ?)", 
                         (tg_id, test_kod, ism_familiya, ball))
        await db.commit()

async def get_rank(test_kod, ball):
    async with aiosqlite.connect(DB_NAME) as db:
        # Bizdan ko'p ball olganlar sonini sanaymiz va 1 qo'shamiz (bu bizning o'rnimiz bo'ladi)
        async with db.execute("SELECT COUNT(*) FROM results WHERE test_kod = ? AND ball > ?", (test_kod, ball)) as cursor:
            result = await cursor.fetchone()
            return result[0] + 1

async def get_test_results(test_kod):
    async with aiosqlite.connect(DB_NAME) as db:
        # Ball bo'yicha kamayish tartibida olamiz
        async with db.execute("SELECT ism_familiya, ball FROM results WHERE test_kod = ? ORDER BY ball DESC", (test_kod,)) as cursor:
            return await cursor.fetchall()