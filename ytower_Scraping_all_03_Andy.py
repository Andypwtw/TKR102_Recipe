json
import json
import random
import time
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup
from curl_cffi import requests
import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

CATEGORIES = [
    # 【主菜種類】
    {"name": "蛋", "query": "蛋", "type": "MAINFOOD"},
    {"name": "牛肉", "query": "牛肉", "type": "MAINFOOD"},
    {"name": "豬肉", "query": "豬肉", "type": "MAINFOOD"},
    {"name": "雞肉", "query": "雞肉", "type": "MAINFOOD"},
    {"name": "羊肉", "query": "羊肉", "type": "MAINFOOD"},
    {"name": "鴨肉", "query": "鴨肉", "type": "MAINFOOD"},
    {"name": "鵝肉", "query": "鵝肉", "type": "MAINFOOD"},
    {"name": "魚肉", "query": "魚肉", "type": "MAINFOOD"},
    {"name": "貝類", "query": "貝類", "type": "MAINFOOD"},
    {"name": "魷魚_花枝", "query": "頭足類及軟體族類", "type": "MAINFOOD"},
    {"name": "蝦_蟹", "query": "甲殼類", "type": "MAINFOOD"},
    {"name": "豆腐", "query": "豆腐", "type": "MAINFOOD"},
    {"name": "蒟蒻", "query": "蒟蒻類", "type": "MAINFOOD"},
    {"name": "根莖類", "query": "根莖類", "type": "MAINFOOD"},
    {"name": "葉菜類", "query": "葉菜類", "type": "MAINFOOD"},
    {"name": "瓜果類", "query": "瓜果類", "type": "MAINFOOD"},
    {"name": "水果類", "query": "水果類", "type": "MAINFOOD"},
    {"name": "海菜_菇蕈", "query": "海菜菇蕈類", "type": "MAINFOOD"},
    {"name": "種子_核果", "query": "種子核果類", "type": "MAINFOOD"},
    {"name": "中式點心", "query": "中式點心", "type": "MAINFOOD"},
    {"name": "西式點心", "query": "西式點心", "type": "MAINFOOD"},
    {"name": "米飯_米食", "query": "米食及米類製品", "type": "MAINFOOD"},
    {"name": "豆干_腐皮", "query": "豆干、豆包、腐皮類製品", "type": "MAINFOOD"},
    {"name": "麵食_麵粉", "query": "麵食及麵粉類製品", "type": "MAINFOOD"},
    # 【國家別】
    {"name": "中式料理", "query": "中式料理", "type": "COUNTRY"},
    {"name": "韓式料理", "query": "韓式料理", "type": "COUNTRY"},
    {"name": "西式料理", "query": "西式料理", "type": "COUNTRY"},
    {"name": "南洋料理", "query": "南洋料理", "type": "COUNTRY"},
    {"name": "日式料理", "query": "日式料理", "type": "COUNTRY"},
    {"name": "其他料理", "query": "其他料理", "type": "COUNTRY"},
    # 【菜式類別】
    {"name": "主菜", "query": "主菜", "type": "KIND"},
    {"name": "前菜", "query": "開胃前菜", "type": "KIND"},
    {"name": "湯", "query": "湯", "type": "KIND"},
    {"name": "冰品", "query": "冰品", "type": "KIND"},
    {"name": "點心", "query": "點心", "type": "KIND"},
    {"name": "飯食", "query": "飯食", "type": "KIND"},
    {"name": "粥品", "query": "粥品", "type": "KIND"},
    {"name": "麵食", "query": "麵食", "type": "KIND"},
    {"name": "飲料", "query": "飲料", "type": "KIND"},
    # 【葷素別】
    {"name": "葷食", "query": "葷食", "type": "VEGETARIA"},
    {"name": "素食", "query": "素食", "type": "VEGETARIA"},
    # 【烘焙專區】
    {"name": "蛋糕", "query": "蛋糕", "type": "RETYPE"},
    {"name": "西點", "query": "西點", "type": "RETYPE"},
    {"name": "麵包", "query": "麵包", "type": "RETYPE"},
    {"name": "餅乾", "query": "餅乾", "type": "RETYPE"},
]


def fetch_all_links_from_url(search_url):
    options = webdriver.ChromeOptions()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"
    )

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=options
    )
    driver.get(search_url)

    last_height = driver.execute_script("return document.body.scrollHeight")
    while True:
        driver.execute_script(
            "window.scrollTo(0, document.body.scrollHeight);"
        )
        time.sleep(2.0)
        new_height = driver.execute_script("return document.body.scrollHeight")

        if new_height == last_height:
            time.sleep(1.5)
            new_height = driver.execute_script(
                "return document.body.scrollHeight"
            )
            if new_height == last_height:
                break
        last_height = new_height

    soup = BeautifulSoup(driver.page_source, "html.parser")
    driver.quit()

    base_url = "https://www.ytower.com.tw/recipe/"
    recipe_links = []
    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]
        if "seq=" in href.lower():
            full_url = urljoin(base_url, href)
            if full_url not in recipe_links:
                recipe_links.append(full_url)

    return recipe_links


def scrape_category_data(cat_info):
    category_name = cat_info["name"]
    query_param = cat_info["query"]
    param_type = cat_info["type"]

    encoded_keyword = quote(query_param, encoding="big5")
    search_url = f"https://www.ytower.com.tw/recipe/recipe-search.asp?{param_type}={encoded_keyword}"

    print(f"\n==========================================")
    print(f"正在讀取分類列表：【{category_name}】")
    recipe_links = fetch_all_links_from_url(search_url)
    total_links = len(recipe_links)

    print(f"【{category_name}】共找到 {total_links} 筆食譜，開始抓取詳細資料...")
    if not recipe_links:
        return []

    scraped_data = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.ytower.com.tw/recipe/",
    }

    for index, link in enumerate(recipe_links, 1):
        print(f"[{category_name}] ({index}/{total_links}) 爬取中: {link}")
        time.sleep(random.uniform(1.5, 3.0))

        try:
            res = requests.get(link, headers=headers, impersonate="chrome120")
            page_soup = BeautifulSoup(
                res.content.decode("big5", errors="ignore"), "html.parser"
            )

            title_tag = page_soup.find("h1") or page_soup.find("title")
            title = (
                title_tag.get_text(strip=True)
                .replace("食譜:", "")
                .replace(":www.ytower.com.tw", "")
                .replace("www.ytower.com.tw", "")
                .strip(":- ")
                if title_tag
                else "未知食譜"
            )

            keywords = [
                meta["content"].strip()
                for meta in page_soup.find_all(
                    "meta", attrs={"name": "keywords"}
                )
                if meta.get("content")
            ]

            ingredients = []
            ing_ul = page_soup.find("ul", class_="ingredient")
            if ing_ul:
                for li in ing_ul.find_all("li"):
                    if "【材" in li.get_text():
                        continue
                    name_tag = li.find(class_="ingredient_name")
                    amount_tag = li.find(class_="ingredient_amount")
                    if name_tag:
                        a_tag = name_tag.find("a")
                        name = (
                            a_tag.get_text(strip=True)
                            if a_tag
                            else name_tag.get_text(strip=True)
                        )
                        amount = (
                            amount_tag.get_text(strip=True)
                            if amount_tag
                            else ""
                        )
                        if amount and amount in name:
                            name = name.replace(amount, "").strip()
                        if name:
                            ingredients.append(f"{name} {amount}".strip())

            steps = [
                li.get_text(strip=True)
                for li in page_soup.find_all("li", class_="step")
                if li.get_text(strip=True)
            ]

            # 抓取網頁實際上的「上線日期」
            time_tag = page_soup.find("time")
            if time_tag and time_tag.get("datetime"):
                pub_date = time_tag["datetime"].strip()
            elif time_tag:
                pub_date = time_tag.get_text(strip=True)
            else:
                pub_date = ""

            scraped_data.append(
                {
                    "分類名稱": category_name,
                    "食譜名稱": title,
                    "關鍵字": ", ".join(keywords),
                    "食譜網址": link,
                    "材料": " | ".join(ingredients),
                    "做法步驟": "\n".join(steps),
                    "上線日期": pub_date,
                }
            )
        except Exception as e:
            print(f"失敗 ({link}): {e}")

    json_filename = f"{category_name}.json"
    csv_filename = f"{category_name}.csv"

    with open(json_filename, "w", encoding="utf-8") as f:
        json.dump(scraped_data, f, ensure_ascii=False, indent=2)

    df = pd.DataFrame(scraped_data)
    df.to_csv(csv_filename, index=False, encoding="utf-8-sig")
    print(f"【{category_name}】單一分類檔案已成功儲存！")

    return scraped_data


if __name__ == "__main__":
    all_results = []
    print(f"開始執行全站爬蟲，總計 {len(CATEGORIES)} 個分類...")

    for cat in CATEGORIES:
        data = scrape_category_data(cat)
        all_results.extend(data)

    if all_results:
        print(f"\n全站爬取完成！共收集 {len(all_results)} 筆食譜，寫入總彙整檔...")
        with open("ytower_all_recipes.json", "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)

        df_all = pd.DataFrame(all_results)
        df_all.to_csv(
            "ytower_all_recipes.csv", index=False, encoding="utf-8-sig"
        )
        print("總檔儲存完畢：ytower_all_recipes.json / ytower_all_recipes.csv")
