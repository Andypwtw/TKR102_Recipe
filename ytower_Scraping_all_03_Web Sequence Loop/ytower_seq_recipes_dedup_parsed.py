import json
import re
import unicodedata
from fractions import Fraction
from difflib import SequenceMatcher

# ==========================================
# 1. 基礎設定與字典配置
# ==========================================

# 定義要忽略的「適量/無數字」定性關鍵字列表
QUALITATIVE_WORDS = ["少許", "適量", "隨意", "酌量", "適當", "微量", "數滴"]

# 中文數字轉換
CN_NUM = {
    '零': 0, '一': 1, '二': 2, '兩': 2, '三': 3, '四': 4,
    '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10,
    '半': 0.5
}

# 基礎單位對應公克數 (已補上 捆/梱)
BASE_UNIT_TO_GRAMS = {
    "kg": 1000.0, "公斤": 1000.0, "公升": 1000.0, "l": 1000.0,
    "磅": 453.59, "lb": 453.59, "lbs": 453.59,
    "盎司": 28.35, "oz": 28.35,
    "g": 1.0, "克": 1.0, "公克": 1.0, "公": 1.0, "毫克": 0.001, "mg": 0.001,
    "斤": 600.0, "台斤": 600.0, "兩": 37.5, "錢": 3.75,
    "大匙": 15.0, "大茶匙": 15.0, "湯匙": 15.0, "餐匙": 15.0,
    "匙": 10.0, "平匙": 5.0, "滿匙": 8.0,
    "小匙": 5.0, "茶匙": 5.0, "小茶匙": 5.0, "細匙": 2.5,
    "杯": 200.0, "碗": 250.0, "盤": 200.0, "鍋": 1000.0,
    "棵": 200.0, "顆": 100.0, "個": 100.0, "條": 100.0, "根": 100.0, "支": 100.0,
    "枝": 10.0, "株": 15.0, "圈": 10.0, "撮": 0.5,
    "隻": 500.0, "尾": 200.0, "塊": 50.0, "片": 30.0, "張": 10.0, "段": 30.0,
    "瓣": 5.0, "粒": 5.0, "朵": 15.0,
    "把": 100.0, "束": 30.0, "葉": 5.0, "份": 50.0, "人份": 250.0,
    "捆": 40.0, "梱": 40.0,  # 新增單位：捆 / 梱
    "包": 200.0, "盒": 300.0, "罐": 300.0, "小罐": 150.0, "瓶": 300.0,
    "cc": 1.0, "c.c": 1.0, "c.c.": 1.0, "㏄": 1.0,
    "毫升": 1.0, "ml": 1.0,
    "滴": 0.1, "數滴": 0.5, "少許": 1.0, "適量": 1.0, "隨意": 1.0, "酌量": 1.0
}

# 特定食材的單位比重
INGREDIENT_SPECIFIC_WEIGHTS = {
    '辣椒': {'條': 10.0, '根': 10.0, '支': 10.0, '片': 2.0, '顆': 5.0, '杯': 120.0},
    '紅辣椒': {'條': 10.0, '根': 10.0, '支': 10.0, '片': 2.0, '顆': 5.0, '杯': 120.0},
    '青辣椒': {'條': 15.0, '根': 15.0, '支': 15.0, '片': 3.0, '顆': 8.0, '杯': 120.0},
    '薑': {'片': 5.0, '塊': 15.0, '絲': 1.0, '末': 2.0, '顆': 10.0, '支': 20.0},
    '薑片': {'片': 5.0, '塊': 10.0, '顆': 10.0},
    '老薑': {'片': 6.0, '塊': 20.0},
    '嫩薑': {'片': 4.0, '塊': 15.0},
    '蒜': {'顆': 5.0, '瓣': 5.0, '頭': 35.0, '片': 2.0, '末': 3.0, '杯': 130.0},
    '蒜頭': {'顆': 5.0, '瓣': 5.0, '頭': 35.0, '片': 2.0, '末': 3.0, '杯': 130.0},
    '大蒜': {'顆': 5.0, '瓣': 5.0, '頭': 35.0, '片': 2.0, '末': 3.0, '杯': 130.0},
    '青蒜': {'支': 30.0, '根': 30.0, '段': 10.0, '條': 30.0},
    '青蒜段': {'段': 10.0, '支': 30.0, '根': 30.0},
    '蔥': {'支': 15.0, '根': 15.0, '段': 5.0, '條': 15.0, '把': 50.0},
    '蔥段': {'段': 5.0, '支': 15.0},
    '香菜': {'株': 5.0, '把': 20.0, '棵': 5.0, '根': 5.0}
}

CANONICAL_MAPPING = {
    '太白粉': '樹薯粉',
    '紅辣椒': '辣椒',
    '綠辣椒': '辣椒',
    '青辣椒': '辣椒'
}

PREP_TYPES = []

# 保護清單：防止粉絲、冬粉、肉絲等名稱被 prep_type 誤切
EXCLUDED_PREP_NAMES = {"粉絲", "冬粉", "肉絲", "絞肉", "魚片", "薑絲", "蔥絲", "筍絲" ,"肉片"}

# 自動擴充前綴單位 (小、大、中)
UNIT_TO_GRAMS = dict(BASE_UNIT_TO_GRAMS)
PREFIXES = {"小": 0.5, "大": 1.5, "中": 1.0}

for u, g in BASE_UNIT_TO_GRAMS.items():
    if u not in ["少許", "適量", "隨意", "酌量", "cc", "c.c", "c.c.", "㏄", "g", "ml", "kg", "mg", "毫克", "l", "oz"]:
        for prefix, ratio in PREFIXES.items():
            mod_unit = f"{prefix}{u}"
            if mod_unit not in UNIT_TO_GRAMS:
                UNIT_TO_GRAMS[mod_unit] = round(g * ratio, 3)

FILTERED_UNITS = [u for u in UNIT_TO_GRAMS.keys() if u not in ["油", "粉"]]
SORTED_UNITS = sorted(FILTERED_UNITS, key=lambda x: len(x), reverse=True)
UNITS_REGEX = "|".join(re.escape(u) for u in SORTED_UNITS)


# ==========================================
# 2. 食材 Parsing 工具函式
# ==========================================

def clean_text(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFKC', text)
    return text.strip()

def clean_text_for_compare(text):
    """去重比對用：去除數字、括號、底線與空格等雜訊"""
    if not text:
        return ""
    text = re.sub(r'[\(\（].*?[\)\）]', '', text)
    text = re.sub(r'[\d\s_\-∼~]', '', text)
    return text.lower().strip()

def parse_cn_numeric(text):
    if not text:
        return None
    if text in CN_NUM:
        return float(CN_NUM[text])
    if text == '十一': return 11.0
    if text == '十二': return 12.0
    cn_range = re.search(r'([一二兩三四五六七八九十])\s*[∼~-至]\s*([一二兩三四五六七八九十])', text)
    if cn_range:
        v1 = CN_NUM.get(cn_range.group(1), 1)
        v2 = CN_NUM.get(cn_range.group(2), 1)
        return (v1 + v2) / 2.0
    return None

def convert_fraction(text):
    if not text:
        return None
    cn_val = parse_cn_numeric(text)
    if cn_val is not None:
        return cn_val

    mixed_frac = re.search(r'(\d+)\s*又\s*(\d+/\d+)', text)
    if mixed_frac:
        whole = float(mixed_frac.group(1))
        frac = float(Fraction(mixed_frac.group(2)))
        return whole + frac

    half_with_num = re.search(r'(\d+)(?:[^\d]*?)半', text)
    if half_with_num:
        return float(half_with_num.group(1)) + 0.5
        
    if '半' in text:
        return 0.5

    range_match = re.search(r'(\d+(?:\.\d+)?)\s*[∼~-]\s*(\d+(?:\.\d+)?)', text)
    if range_match:
        start, end = float(range_match.group(1)), float(range_match.group(2))
        return (start + end) / 2.0

    frac_match = re.search(r'(\d+/\d+)', text)
    if frac_match:
        try:
            return float(Fraction(frac_match.group(1)))
        except ZeroDivisionError:
            return None
            
    num_match = re.search(r'(\d+(?:\.\d+)?)', text)
    if num_match:
        return float(num_match.group(1))
        
    return None

def get_ingredient_specific_weight(name, unit):
    if not name or not unit:
        return None
    if name in INGREDIENT_SPECIFIC_WEIGHTS:
        if unit in INGREDIENT_SPECIFIC_WEIGHTS[name]:
            return INGREDIENT_SPECIFIC_WEIGHTS[name][unit]

    for ing_key, unit_map in INGREDIENT_SPECIFIC_WEIGHTS.items():
        if ing_key in name:
            if unit in unit_map:
                return unit_map[unit]
    return None

def parse_prep_type_and_canonical(raw_name):
    """解析食材狀態與同義名 (加入保護清單機制)"""
    if not raw_name:
        return raw_name, raw_name, None
    
    # 若食材名稱在保護清單中，不拆分 prep_type
    if raw_name in EXCLUDED_PREP_NAMES:
        canonical_name = CANONICAL_MAPPING.get(raw_name, raw_name)
        return raw_name, canonical_name, None

    prep_type = None
    cleaned_name = raw_name
    
    for pt in PREP_TYPES:
        if cleaned_name.endswith(pt) and len(cleaned_name) > len(pt):
            prep_type = pt
            cleaned_name = cleaned_name[:-len(pt)]
            break

    canonical_name = CANONICAL_MAPPING.get(raw_name, CANONICAL_MAPPING.get(cleaned_name, cleaned_name))
    return cleaned_name, canonical_name, prep_type

def parse_ingredient_item(raw_item):
    """將單一食材字串解析為物件結構"""
    raw_clean = clean_text(raw_item)
    item_proc = re.sub(r'^\s*(?:[A-Za-z0-9]+[\.．、\s]+|\(\d+\)\s*)', '', raw_clean)
    item_proc = re.sub(r'\([^\)]*\)|（[^）]*）', '', item_proc).strip()

    raw_name, spec, unit, amount_val = None, None, None, None

    # 匹配定性詞 (少許/適量/數滴等)
    non_num_match = re.search(r'^(.*?)\s*(少許|適量|酌量|隨意|數滴)$', item_proc)

    if non_num_match and non_num_match.group(1).strip():
        raw_name = non_num_match.group(1).strip()
        spec = non_num_match.group(2).strip()
        unit = spec
        amount_val = None
    else:
        prefix_pattern = rf'^([約\d\./∼~-]*\s*(?:{UNITS_REGEX}))\s+(.+)$'
        prefix_match = re.search(prefix_pattern, item_proc, re.IGNORECASE)
        
        if prefix_match:
            spec = prefix_match.group(1).strip()
            raw_name = prefix_match.group(2).strip()
            unit_match = re.search(rf'({UNITS_REGEX})', spec, re.IGNORECASE)
            unit = unit_match.group(1) if unit_match else spec
            amount_val = convert_fraction(spec)
        else:
            pattern_with_unit = rf'^(.*?)\s*([約\d\./∼~-零一二兩三四五六七八九十]+\s*(?:又\s*\d+(?:/\d+)?)?\s*(?:{UNITS_REGEX}))$'
            match = re.search(pattern_with_unit, item_proc, re.IGNORECASE)
            
            if match and match.group(2).strip():
                raw_name = match.group(1).strip()
                spec = match.group(2).strip()
                unit_match = re.search(rf'({UNITS_REGEX})', spec, re.IGNORECASE)
                unit = unit_match.group(1) if unit_match else spec
                amount_val = convert_fraction(spec)
            else:
                pattern_num_only = r'^(.*?)\s*([約\d\./∼~-零一二兩三四五六七八九十]+\s*(?:又\s*\d+(?:/\d+)?)?)\s*$'
                match_num = re.search(pattern_num_only, item_proc)
                
                if match_num and match_num.group(2).strip():
                    raw_name = match_num.group(1).strip()
                    spec = match_num.group(2).strip()
                    unit = "無"
                    amount_val = convert_fraction(spec)
                else:
                    raw_name = item_proc
                    spec = None
                    unit = None
                    amount_val = None

    extracted_name, canonical_name, prep_type = parse_prep_type_and_canonical(raw_name)

    unit_lookup = unit.lower() if unit else None
    amount_g = None
    qty = amount_val if amount_val is not None else 1.0

    if extracted_name and unit:
        specific_weight = get_ingredient_specific_weight(extracted_name, unit)
        if specific_weight is not None:
            amount_g = round(qty * specific_weight, 2)

    if amount_g is None:
        if unit_lookup and unit_lookup in UNIT_TO_GRAMS and UNIT_TO_GRAMS[unit_lookup] is not None:
            multiplier = UNIT_TO_GRAMS[unit_lookup]
            amount_g = round(qty * multiplier, 2)
        elif amount_val is not None:
            amount_g = round(amount_val, 2)
        else:
            amount_g = 1.0

    return {
        "name": canonical_name if canonical_name else extracted_name,
        "amount_text": spec,
        "amount_value": amount_val,
        "unit": unit,
        "amount_g": amount_g,
        "raw": raw_item.strip(),
        "raw_name": raw_name,
        "canonical_name": canonical_name,
        "prep_type": prep_type
    }

def is_invalid_missing_value(item):
    """檢查材料是否為無效缺失值（沒數值且沒有少許/適量/數滴等定性詞）"""
    raw_text = item.get("raw", "")
    amount_val = item.get("amount_value")
    
    if amount_val is None:
        if not any(word in raw_text for word in QUALITATIVE_WORDS):
            return True  # 判定為無效異常項目，需去除
    return False


# ==========================================
# 3. 去重與比對邏輯
# ==========================================

def get_ingredient_names_set(recipe):
    """取得食譜解析後的食材名稱 Set"""
    ingredients = recipe.get("材料解析", [])
    names = set()
    for item in ingredients:
        name = item.get("name", "").strip()
        if name:
            names.add(name)
    return names

def calculate_jaccard_similarity(set1, set2):
    """計算 Jaccard 相似度"""
    if not set1 or not set2:
        return 0.0
    intersection = len(set1.intersection(set2))
    union = len(set1.union(set2))
    return intersection / union if union > 0 else 0.0

def remove_duplicates(recipes, name_threshold=0.7, combined_threshold=0.85):
    """完全與模糊比對去重"""
    unique_recipes = []
    removed_count = 0

    print(f"\n[步驟 2] 開始進行食譜去重 (綜合門檻值: {combined_threshold})...\n")

    for current in recipes:
        curr_seq = current.get("SEQ", "")
        curr_name = current.get("食譜名稱", "")
        curr_clean_name = clean_text_for_compare(curr_name)
        curr_ingredients = get_ingredient_names_set(current)

        is_duplicate = False

        for saved in unique_recipes:
            saved_name = saved.get("食譜名稱", "")
            saved_clean_name = clean_text_for_compare(saved_name)
            saved_ingredients = get_ingredient_names_set(saved)

            # 條件 1：名稱完全相同直接剔除
            if curr_clean_name and curr_clean_name == saved_clean_name:
                is_duplicate = True
                removed_count += 1
                print(f"❌ 剔除【完全重複】: [{curr_seq}] {curr_name} (相同於 [{saved.get('SEQ')}] {saved_name})")
                break

            # 條件 2：名稱相似 + 材料高度相似
            name_sim = SequenceMatcher(None, curr_clean_name, saved_clean_name).ratio()
            if name_sim < name_threshold:
                continue

            ing_sim = calculate_jaccard_similarity(curr_ingredients, saved_ingredients)

            if curr_ingredients and saved_ingredients:
                combined_sim = (name_sim * 0.6) + (ing_sim * 0.4)
            else:
                combined_sim = name_sim

            if combined_sim >= combined_threshold:
                is_duplicate = True
                removed_count += 1
                print(f"❌ 剔除【高度相似】: [{curr_seq}] {curr_name}")
                print(f"   ↳ 相似於 [{saved.get('SEQ')}] {saved_name} | 得分: {combined_sim:.2%} (名稱: {name_sim:.2%}, 材料: {ing_sim:.2%})")
                break

        if not is_duplicate:
            unique_recipes.append(current)

    print(f"\n去重完成！共剔除 {removed_count} 筆重複食譜。")
    return unique_recipes


# ==========================================
# 4. 主程式執行
# ==========================================

def main():
    input_file = "ytower_seq_recipes.json"
    output_file = "ytower_seq_recipes_dedup_parsed.json"

    try:
        with open(input_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        print(f"[步驟 1] 開始解析材料與過濾異常資料 (總筆數: {len(data)})...")

        parsed_data = []
        removed_ingredient_count = 0
        removed_recipe_count = 0

        for recipe in data:

            if isinstance(recipe, dict):

                # ==========================================
                # 檢查整筆食譜是否包含 �
                # 只要任何欄位出現 �，整筆食譜刪除
                # ==========================================
                recipe_text = json.dumps(
                    recipe,
                    ensure_ascii=False
                )

                if "�" in recipe_text:
                    removed_recipe_count += 1

                    seq = recipe.get("SEQ", "")
                    recipe_name = recipe.get("食譜名稱", "")

                    print(
                        f"❌ 刪除異常食譜: "
                        f"[{seq}] {recipe_name} "
                        f"(內容包含 �)"
                    )

                    continue

                # ==========================================
                # 原本的材料解析
                # ==========================================
                parsed_recipe = recipe.copy()
                raw_ingredients_str = recipe.get("材料", "")

                if raw_ingredients_str:

                    raw_list = [
                        item.strip()
                        for item in raw_ingredients_str.split('|')
                        if item.strip()
                    ]

                    parsed_ingredients = []

                    for raw_item in raw_list:

                        item_parsed = parse_ingredient_item(raw_item)

                        # 判定並過濾缺數值且無適量詞的無效項目
                        if is_invalid_missing_value(item_parsed):

                            removed_ingredient_count += 1

                        else:
                            parsed_ingredients.append(item_parsed)

                    parsed_recipe["材料解析"] = parsed_ingredients

                parsed_data.append(parsed_recipe)

        print(
            f"\n材料解析完成，共剔除 "
            f"{removed_ingredient_count} 項異常無數值材料。"
        )

        print(
            f"共刪除 {removed_recipe_count} 筆 "
            f"包含「�」的異常食譜。"
        )

        # ==========================================
        # 執行食譜層級去重
        # ==========================================
        final_deduped_data = remove_duplicates(
            parsed_data,
            name_threshold=0.7,
            combined_threshold=0.85
        )

        # ==========================================
        # 匯出最終結果
        # ==========================================
        with open(output_file, "w", encoding="utf-8") as f:

            json.dump(
                final_deduped_data,
                f,
                ensure_ascii=False,
                indent=2
            )

        print(
            f"\n全流程完成！最終保留 "
            f"{len(final_deduped_data)} 筆食譜，"
            f"已儲存至 '{output_file}'。"
        )

    except FileNotFoundError:

        print(
            f"錯誤：找不到輸入檔案 '{input_file}'。"
        )

    except Exception as e:

        print(
            f"處理過程中發生錯誤: {e}"
        )


if __name__ == "__main__":
    main()
