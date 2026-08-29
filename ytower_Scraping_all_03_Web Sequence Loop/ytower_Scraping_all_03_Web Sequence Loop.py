from datetime import datetime
import json
import os
import random
import sqlite3
import time
import pandas as pd
import requests
from bs4 import BeautifulSoup


# ============================================================
# 基本設定
# ============================================================

DB_FILE = "ytower_recipes.db"

CHECKPOINT_FILE = "progress_checkpoint.json"
OUTPUT_CSV = "ytower_seq_recipes.csv"
OUTPUT_JSON = "ytower_seq_recipes.json"

# 每個 Prefix 連續找不到幾筆後，視為目前追到尾端
MAX_NOT_FOUND_LIMIT = 50

# 下次執行時，從最後找到的位置往前回頭檢查
BACKTRACK_COUNT = 10

# 每新增幾筆資料就同步 CSV / JSON
SAVE_BATCH_SIZE = 50

# 每成功取得幾個食譜頁面後冷卻
COOLDOWN_SUCCESS_COUNT = 50

# HTTP timeout
REQUEST_TIMEOUT = 20

# 最大 SEQ
MAX_SEQ_NUMBER = 5000


# ============================================================
# SQLite
# ============================================================

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS recipes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,

            SEQ TEXT NOT NULL UNIQUE,

            食譜名稱 TEXT,
            上線日期 TEXT,
            關鍵字 TEXT,
            食譜網址 TEXT,
            材料 TEXT,
            做法步驟 TEXT,

            created_at TEXT NOT NULL
        )
    """)

    conn.commit()

    return conn


def recipe_exists(conn, seq):
    cursor = conn.execute(
        """
        SELECT 1
        FROM recipes
        WHERE SEQ = ?
        LIMIT 1
        """,
        (seq,),
    )

    return cursor.fetchone() is not None


def insert_recipe(conn, data):
    """
    新增食譜。

    SEQ 完全保留網站原始寫法。
    """

    now = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    cursor = conn.execute(
        """
        INSERT OR IGNORE INTO recipes (
            SEQ,
            食譜名稱,
            上線日期,
            關鍵字,
            食譜網址,
            材料,
            做法步驟,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["SEQ"],
            data["食譜名稱"],
            data["上線日期"],
            data["關鍵字"],
            data["食譜網址"],
            data["材料"],
            data["做法步驟"],
            now,
        ),
    )

    return cursor.rowcount == 1


# ============================================================
# Checkpoint
# ============================================================

def load_checkpoint():

    if not os.path.exists(
        CHECKPOINT_FILE
    ):
        return {}

    try:

        with open(
            CHECKPOINT_FILE,
            "r",
            encoding="utf-8",
        ) as f:

            data = json.load(f)

        if isinstance(data, dict):

            return {
                str(k): int(v)
                for k, v in data.items()
            }

    except Exception as e:

        print(
            f"⚠️ checkpoint 讀取失敗：{e}"
        )

    return {}


def save_checkpoint(checkpoint):

    temp_file = (
        CHECKPOINT_FILE + ".tmp"
    )

    with open(
        temp_file,
        "w",
        encoding="utf-8",
    ) as f:

        json.dump(
            checkpoint,
            f,
            ensure_ascii=False,
            indent=4,
        )

    os.replace(
        temp_file,
        CHECKPOINT_FILE,
    )


# ============================================================
# Prefix
# ============================================================

def generate_prefixes(
    letters="ABCDEFGHI",
    num1_range=(1, 10),
):

    prefixes = []

    for letter in letters:

        for n1 in range(
            num1_range[0],
            num1_range[1] + 1,
        ):

            prefixes.append(
                f"{letter}{n1:02d}"
            )

    return prefixes


# ============================================================
# SEQ
# ============================================================

def generate_seq_for_prefix(
    prefix,
    start_num,
    end_num=MAX_SEQ_NUMBER,
):
    """
    非常重要：

    保留網站原本兩種格式：

        A01-0001
        A01-001

    不做任何轉換。
    """

    for n2 in range(
        start_num,
        end_num + 1,
    ):

        # 4 位數
        yield f"{prefix}-{n2:04d}"

        # 3 位數
        if n2 < 1000:
            yield f"{prefix}-{n2:03d}"


# ============================================================
# 食譜解析
# ============================================================

def parse_recipe_by_seq(
    seq,
    session,
):

    url = (
        "https://www.ytower.com.tw/"
        f"recipe/iframe-recipe.asp?seq={seq}"
    )

    try:

        response = session.get(
            url,
            timeout=REQUEST_TIMEOUT,
        )

        response.encoding = "big5"

        if response.status_code != 200:
            return None

        soup = BeautifulSoup(
            response.text,
            "html.parser",
        )

        title_el = soup.select_one(
            "#recipe_name h2 a"
        )

        if (
            not title_el
            or not title_el.text.strip()
        ):
            return None

        title = title_el.text.strip()

        # ----------------------------------------------------
        # 日期
        # ----------------------------------------------------

        time_el = soup.select_one(
            "#recipe_info time"
        )

        if time_el:

            publish_date = (
                time_el.get(
                    "datetime",
                    "",
                ).strip()
                or time_el.text.strip()
            )

        else:

            publish_date = ""

        # ----------------------------------------------------
        # 關鍵字
        # ----------------------------------------------------

        keywords = [
            a.text.strip()
            for a in soup.select(
                "div.recie_tag a"
            )
            if a.text.strip()
        ]

        # ----------------------------------------------------
        # 材料
        # ----------------------------------------------------

        ingredients = []

        for li in soup.select(
            "#recipe_item ul.ingredient li"
        ):

            name_a = li.select_one(
                ".ingredient_name a"
            )

            amount_span = li.select_one(
                ".ingredient_amount"
            )

            if name_a and amount_span:

                ingredients.append(
                    f"{name_a.text.strip()} "
                    f"{amount_span.text.strip()}"
                )

            elif name_a:

                ingredients.append(
                    name_a.text.strip()
                )

        # ----------------------------------------------------
        # 做法
        # ----------------------------------------------------

        steps = [
            li.text.strip()
            for li in soup.select(
                "#recipe_info li.step"
            )
            if li.text.strip()
        ]

        return {
            "SEQ": seq,
            "食譜名稱": title,
            "上線日期": publish_date,
            "關鍵字": ", ".join(keywords),
            "食譜網址": url,
            "材料": " | ".join(ingredients),
            "做法步驟": "\n".join(steps),
        }

    except requests.RequestException as e:

        print(
            f"  └─ 網路錯誤 ({seq}): {e}"
        )

        return None

    except Exception as e:

        print(
            f"  └─ 解析錯誤 ({seq}): {e}"
        )

        return None


# ============================================================
# SQLite 取資料
# ============================================================

def get_recipes_after_id(
    conn,
    last_id,
):

    cursor = conn.execute(
        """
        SELECT
            id,
            SEQ,
            食譜名稱,
            上線日期,
            關鍵字,
            食譜網址,
            材料,
            做法步驟
        FROM recipes
        WHERE id > ?
        ORDER BY id
        """,
        (last_id,),
    )

    columns = [
        "id",
        "SEQ",
        "食譜名稱",
        "上線日期",
        "關鍵字",
        "食譜網址",
        "材料",
        "做法步驟",
    ]

    return [
        dict(zip(columns, row))
        for row in cursor.fetchall()
    ]


# ============================================================
# 同步進度
# ============================================================

def load_export_state():

    state_file = (
        "export_sync_state.json"
    )

    if not os.path.exists(
        state_file
    ):
        return {
            "last_exported_id": 0
        }

    try:

        with open(
            state_file,
            "r",
            encoding="utf-8",
        ) as f:

            data = json.load(f)

        return {
            "last_exported_id": int(
                data.get(
                    "last_exported_id",
                    0,
                )
            )
        }

    except Exception:

        return {
            "last_exported_id": 0
        }


def save_export_state(
    last_exported_id,
):

    state_file = (
        "export_sync_state.json"
    )

    temp_file = (
        state_file + ".tmp"
    )

    with open(
        temp_file,
        "w",
        encoding="utf-8",
    ) as f:

        json.dump(
            {
                "last_exported_id":
                    last_exported_id
            },
            f,
            indent=4,
        )

    os.replace(
        temp_file,
        state_file,
    )


# ============================================================
# CSV 增量同步
# ============================================================

def append_to_csv(
    data,
):
    """
    只追加新增資料。
    """

    if not data:
        return

    columns = [
        "SEQ",
        "食譜名稱",
        "上線日期",
        "關鍵字",
        "食譜網址",
        "材料",
        "做法步驟",
    ]

    df = pd.DataFrame(
        data,
        columns=columns,
    )

    file_exists = os.path.exists(
        OUTPUT_CSV
    )

    df.to_csv(
        OUTPUT_CSV,
        mode="a" if file_exists else "w",
        header=not file_exists,
        index=False,
        encoding="utf-8-sig",
    )


# ============================================================
# JSON 同步
# ============================================================

def append_to_json_array(
    data,
):
    """
    保持標準 JSON array。

    如果檔案不存在：
        建立完整 array

    如果存在：
        讀取目前 JSON array，
        加入新增資料後使用暫存檔替換。

    由於資料量約 2～3 萬筆，
    這個方式仍然可以接受。

    真正不重新從 SQLite 讀取全部資料，
    只使用目前 JSON 檔案內容。
    """

    if not data:
        return

    clean_data = []

    for item in data:

        clean_data.append(
            {
                "SEQ": item["SEQ"],
                "食譜名稱": item["食譜名稱"],
                "上線日期": item["上線日期"],
                "關鍵字": item["關鍵字"],
                "食譜網址": item["食譜網址"],
                "材料": item["材料"],
                "做法步驟": item["做法步驟"],
            }
        )

    existing_data = []

    if os.path.exists(
        OUTPUT_JSON
    ):

        try:

            with open(
                OUTPUT_JSON,
                "r",
                encoding="utf-8",
            ) as f:

                existing_data = json.load(
                    f
                )

            if not isinstance(
                existing_data,
                list,
            ):

                existing_data = []

        except Exception as e:

            print(
                f"⚠️ JSON 讀取失敗：{e}"
            )

            print(
                "   將重新建立 JSON。"
            )

            existing_data = []

    existing_data.extend(
        clean_data
    )

    temp_file = (
        OUTPUT_JSON + ".tmp"
    )

    with open(
        temp_file,
        "w",
        encoding="utf-8",
    ) as f:

        json.dump(
            existing_data,
            f,
            ensure_ascii=False,
            indent=4,
        )

    os.replace(
        temp_file,
        OUTPUT_JSON,
    )


# ============================================================
# 同步 CSV / JSON
# ============================================================

def sync_export_files(
    conn,
):
    """
    找出 SQLite 裡尚未同步到 CSV / JSON 的資料。

    只處理新增部分。
    """

    state = load_export_state()

    last_exported_id = state[
        "last_exported_id"
    ]

    new_data = get_recipes_after_id(
        conn,
        last_exported_id,
    )

    if not new_data:

        return 0

    # --------------------------------------------------------
    # CSV
    # --------------------------------------------------------

    append_to_csv(
        new_data
    )

    # --------------------------------------------------------
    # JSON
    # --------------------------------------------------------

    append_to_json_array(
        new_data
    )

    # --------------------------------------------------------
    # 更新同步進度
    # --------------------------------------------------------

    latest_id = new_data[-1]["id"]

    save_export_state(
        latest_id
    )

    print(
        "\n💾 [增量同步完成]"
    )

    print(
        f"   ├─ 本次同步："
        f"{len(new_data):,} 筆"
    )

    print(
        f"   ├─ 最新 SQLite ID："
        f"{latest_id}"
    )

    print(
        f"   ├─ CSV：{OUTPUT_CSV}"
    )

    print(
        f"   └─ JSON：{OUTPUT_JSON}\n"
    )

    return len(new_data)


# ============================================================
# 啟動時檢查輸出檔案
# ============================================================

def repair_export_files(
    conn,
):
    """
    程式啟動時執行。

    如果：

        SQLite 有 30000 筆
        CSV 只有 29950 筆

    就會自動補最後 50 筆。

    不需要人工處理。
    """

    print(
        "\n🔧 檢查 CSV / JSON 同步狀態..."
    )

    synced_count = sync_export_files(
        conn
    )

    if synced_count > 0:

        print(
            f"🔧 已自動補同步 "
            f"{synced_count} 筆。"
        )

    else:

        print(
            "✓ CSV / JSON 已經是最新。"
        )


# ============================================================
# 單一 Prefix
# ============================================================

def crawl_prefix(
    prefix,
    start_num,
    session,
    conn,
    checkpoint,
):

    print(
        "\n" + "-" * 60
    )

    print(
        f"🔎 Prefix：{prefix}"
    )

    print(
        f"📍 起始：{start_num}"
    )

    print(
        f"↩️ 回溯：{BACKTRACK_COUNT}"
    )

    print(
        "-" * 60
    )

    consecutive_not_found = 0

    last_found_num = (
        start_num - 1
    )

    new_count = 0

    success_count = 0

    # --------------------------------------------------------
    # SEQ 掃描
    # --------------------------------------------------------

    for seq in generate_seq_for_prefix(
        prefix,
        start_num,
        MAX_SEQ_NUMBER,
    ):

        print(
            f"[{prefix}] "
            f"正在嘗試：{seq}"
        )

        data = parse_recipe_by_seq(
            seq,
            session,
        )

        # ====================================================
        # 找不到
        # ====================================================

        if data is None:

            consecutive_not_found += 1

            print(
                f"  └─ 無資料 "
                f"({consecutive_not_found}/"
                f"{MAX_NOT_FOUND_LIMIT})"
            )

            if (
                consecutive_not_found
                >= MAX_NOT_FOUND_LIMIT
            ):

                print(
                    f"\n⚠️ [{prefix}] "
                    f"連續 {MAX_NOT_FOUND_LIMIT} "
                    "筆找不到"
                )

                print(
                    f"🛑 [{prefix}] "
                    "暫時認定目前已到尾端"
                )

                checkpoint[prefix] = max(
                    checkpoint.get(
                        prefix,
                        0,
                    ),
                    last_found_num,
                )

                save_checkpoint(
                    checkpoint
                )

                conn.commit()

                # ------------------------------------------------
                # 即使未達 50 筆新增，
                # 也把 SQLite 尚未同步的資料補出去。
                # ------------------------------------------------

                sync_export_files(
                    conn
                )

                return new_count

            time.sleep(
                random.uniform(
                    0.5,
                    1.2,
                )
            )

            continue

        # ====================================================
        # 找到
        # ====================================================

        consecutive_not_found = 0

        try:

            seq_num = int(
                seq.split("-")[1]
            )

        except Exception:

            seq_num = start_num

        last_found_num = max(
            last_found_num,
            seq_num,
        )

        # ----------------------------------------------------
        # checkpoint
        # ----------------------------------------------------

        checkpoint[prefix] = max(
            checkpoint.get(
                prefix,
                0,
            ),
            last_found_num,
        )

        # ----------------------------------------------------
        # 新資料
        # ----------------------------------------------------

        if recipe_exists(
            conn,
            seq,
        ):

            print(
                f"  └─ ✓ 已存在："
                f"{data['食譜名稱']}"
            )

        else:

            inserted = insert_recipe(
                conn,
                data,
            )

            if inserted:

                new_count += 1

                print(
                    f"  └─ 🆕 新增："
                    f"{data['食譜名稱']}"
                )

            else:

                print(
                    f"  └─ ✓ 已存在"
                )

        success_count += 1

        # ----------------------------------------------------
        # checkpoint 立即保存
        # ----------------------------------------------------

        save_checkpoint(
            checkpoint
        )

        # ----------------------------------------------------
        # SQLite commit
        #
        # 不需要每筆 commit，
        # 但不要等整個 Prefix。
        # ----------------------------------------------------

        if (
            success_count % 10 == 0
        ):

            conn.commit()

        # ====================================================
        # 每新增 50 筆
        # ====================================================

        if (
            new_count > 0
            and new_count
            % SAVE_BATCH_SIZE == 0
        ):

            conn.commit()

            print(
                "\n📦 已達到 "
                f"{SAVE_BATCH_SIZE} 筆新增資料"
            )

            sync_export_files(
                conn
            )

        # ----------------------------------------------------
        # 防封鎖延遲
        # ----------------------------------------------------

        time.sleep(
            random.uniform(
                2.5,
                5.0,
            )
        )

        # ----------------------------------------------------
        # 每 50 個成功頁面冷卻
        # ----------------------------------------------------

        if (
            success_count > 0
            and success_count
            % COOLDOWN_SUCCESS_COUNT
            == 0
        ):

            cooldown = random.uniform(
                10.0,
                20.0,
            )

            print(
                f"\n☕ [系統冷卻]"
                f" 成功取得 "
                f"{success_count} 個頁面"
                f"，休息 "
                f"{cooldown:.1f} 秒...\n"
            )

            time.sleep(
                cooldown
            )

    # ========================================================
    # 到達 5000
    # ========================================================

    conn.commit()

    save_checkpoint(
        checkpoint
    )

    # --------------------------------------------------------
    # 把尚未達到 50 筆的資料也同步
    # --------------------------------------------------------

    sync_export_files(
        conn
    )

    print(
        f"\n🏁 [{prefix}] "
        f"已掃描到 {MAX_SEQ_NUMBER}"
    )

    print(
        f"💾 最後找到："
        f"{last_found_num}"
    )

    return new_count


# ============================================================
# 主爬蟲
# ============================================================

def run_sequence_crawler():
    """
    執行一次完整的 SEQ 爬蟲流程。

    執行模式：
    - 沒有 checkpoint：從每個 Prefix 的 1 開始。
    - 有 checkpoint：從最後找到的位置往前回溯 BACKTRACK_COUNT 後繼續。
    - 不再由程式內建「每 7 天」排程；需要更新時直接重新執行本程式即可。
    """

    checkpoint = load_checkpoint()

    print("\n" + "=" * 70)
    print("🚀 YTOWER SEQ 食譜爬蟲")
    print("【單次執行模式】")
    print(f"時間：{time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    conn = get_db_connection()

    try:
        # 啟動時先修復 / 補齊 CSV、JSON
        repair_export_files(conn)

        session = requests.Session()
        session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Referer": "https://www.ytower.com.tw/",
        })

        prefixes = generate_prefixes(
            letters="ABCDEFGHI",
            num1_range=(1, 10),
        )

        total_new = 0

        # 逐 Prefix 執行；checkpoint 只負責「記住跑到哪裡」
        for prefix in prefixes:
            if prefix in checkpoint:
                last_found = checkpoint[prefix]
                start_num = max(1, last_found - BACKTRACK_COUNT)

                print(
                    f"\n📍 [{prefix}] "
                    f"checkpoint={last_found} → 從 {start_num} 繼續"
                )
            else:
                start_num = 1
                print(f"\n🆕 [{prefix}] 沒有 checkpoint → 從 1 開始")

            new_count = crawl_prefix(
                prefix=prefix,
                start_num=start_num,
                session=session,
                conn=conn,
                checkpoint=checkpoint,
            )

            total_new += new_count
            conn.commit()

        # 所有 Prefix 完成後再做一次最終同步
        conn.commit()
        save_checkpoint(checkpoint)
        sync_export_files(conn)

        print("\n🎉 本次完整爬取流程完成。")
        print(f"🆕 本次新增：{total_new:,} 筆")
        print("📌 下次直接重新執行程式即可從 checkpoint 繼續。")

    except KeyboardInterrupt:
        print("\n\n⚠️ 收到 Ctrl+C，中止爬蟲。")
        print("💾 正在保存目前進度...")

        conn.commit()
        save_checkpoint(checkpoint)
        sync_export_files(conn)

        print("\n✓ 目前進度已保存。")
        print("✓ 下次重新啟動會從 checkpoint 繼續。")

    except Exception as e:
        print(f"\n❌ 發生錯誤：{e}")
        print("💾 正在保存目前進度...")

        conn.commit()
        save_checkpoint(checkpoint)
        sync_export_files(conn)

        print("✓ checkpoint 已保存。")
        print("✓ 下次重新啟動會從中斷位置繼續。")
        raise

    finally:
        conn.commit()
        conn.close()

        # session 可能尚未建立（例如 SQLite 初始化失敗）
        if "session" in locals():
            session.close()

    print("\n" + "=" * 70)
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 本次任務結束")
    print("=" * 70)


# ============================================================
# 程式入口
# ============================================================

if __name__ == "__main__":

    print("=" * 60)
    print("YTOWER SEQ 食譜爬蟲")
    print("執行方式：手動啟動一次，完成後程式結束")
    print("SEQ：保留網站 3 位 / 4 位格式")
    print(
        f"連續 {MAX_NOT_FOUND_LIMIT} 筆不存在"
        " → 暫停該 Prefix"
    )
    print(
        f"下次從 checkpoint 回溯 {BACKTRACK_COUNT} 筆"
    )
    print(
        f"每新增 {SAVE_BATCH_SIZE} 筆"
        " → CSV / JSON 同步"
    )
    print("=" * 60)

    # 單次執行；不再在程式內常駐等待或每 7 天自動執行
    run_sequence_crawler()

