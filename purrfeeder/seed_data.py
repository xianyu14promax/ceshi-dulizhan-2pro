"""Seed data for the PurrFeeder dynamic site.

Product ids and attributes match the original static site so the front-end
catalogue, filters and pricing stay consistent with the course deliverable.
"""
from __future__ import annotations

import os

from werkzeug.security import generate_password_hash

CATEGORIES = [
    ("main", "喂食器主机", "Smart Feeders", 1),
    ("parts", "配件", "Accessories", 2),
    ("consumables", "耗材", "Food & Consumables", 3),
]

# 主机 15 款统一命名：PurrFeeder 智能喂食器 + 款式；价格按档位 59~199 每档 $10 递进
# 库存与上下架：6/10/5 为低库存（<30），7 已售罄，12/13/15 为已下架（旧款），其余正常在售
_PRODUCT_STOCK = {
    1: 120, 2: 64, 3: 38, 4: 52, 5: 17, 6: 9, 7: 0, 8: 41,
    9: 73, 10: 12, 11: 88, 12: 60, 13: 46, 14: 35, 15: 95,
}
_PRODUCT_OFF_SHELF = {12, 13, 15}

# (id, cat, name, name_en, price, origin_price, img, sales, newest, pet, multi, cap, tag, description)
_RAW_PRODUCTS = [
    (1, "main", "PurrFeeder 智能喂食器 标准款", "PurrFeeder Smart Feeder Standard", 89, 109, "images/product_1.png", 3200, 3, "通用", "多宠", "5L 以上", "热销 No.1 · 早鸟价", "AI 识别每只宠物，远程记录进食量；5L 双重密封粮仓、静音电机与防卡粮结构。"),
    (2, "main", "PurrFeeder 智能喂食器 静音款", "PurrFeeder Smart Feeder Silent", 119, 139, "images/product_1_silent.jpg", 2800, 5, "通用", "多宠", "3-5L", "", "低噪电机与吸音结构，运行声音低于 35 分贝，适合放在卧室。"),
    (3, "main", "PurrFeeder 智能喂食器 猫用款", "PurrFeeder Smart Feeder Cat", 109, 129, "images/product_1_cat.jpg", 2500, 2, "猫", "单宠", "3L 以下", "", "小份量定时出粮，猫耳造型与防抢食单碗设计，适合单猫家庭。"),
    (4, "main", "PurrFeeder 智能喂食器 犬用款", "PurrFeeder Smart Feeder Dog", 139, None, "images/product_1_dog.jpg", 2100, 4, "狗", "单宠", "3-5L", "", "加大出粮口与宽体双碗，适合中型犬和进食速度快的狗狗。"),
    (5, "main", "PurrFeeder 智能喂食器 大容量款", "PurrFeeder Smart Feeder Large", 169, 189, "images/product_1_large.jpg", 1800, 1, "通用", "多宠", "5L 以上", "", "加高粮仓与更大储量，多宠家庭或长时间外出更省心。"),
    (6, "main", "PurrFeeder 智能喂食器 迷你款", "PurrFeeder Smart Feeder Mini", 79, 99, "images/product_1_cat.jpg", 1700, 6, "猫", "单宠", "3L 以下", "", "紧凑机身，小户型友好，适合单只猫或小型犬。"),
    (7, "main", "PurrFeeder 智能喂食器 Pro 款", "PurrFeeder Smart Feeder Pro", 189, None, "images/product_1_large.jpg", 1600, 7, "通用", "多宠", "5L 以上", "", "大容量与双碗配置，支持多只宠物分餐。"),
    (8, "main", "PurrFeeder 智能喂食器 双碗款", "PurrFeeder Smart Feeder Twin Bowl", 149, 169, "images/product_1_dog.jpg", 1500, 8, "狗", "多宠", "5L 以上", "", "不锈钢双碗设计，减少抢食，适合两只宠物同时进食。"),
    (9, "main", "PurrFeeder 智能喂食器 轻量款", "PurrFeeder Smart Feeder Light", 99, None, "images/product_1_silent.jpg", 1400, 9, "猫", "单宠", "3-5L", "", "轻巧机身与静音出粮，搬家或旅行携带更方便。"),
    (10, "main", "PurrFeeder 智能喂食器 尊享款", "PurrFeeder Smart Feeder Premium", 199, 229, "images/product_1_large.jpg", 1300, 10, "通用", "多宠", "5L 以上", "", "旗舰配置，带称重记录、远程补喂与多重密封。"),
    (11, "main", "PurrFeeder 智能喂食器 基础款", "PurrFeeder Smart Feeder Basic", 69, None, "images/product_1_dog.jpg", 1200, 11, "狗", "单宠", "3L 以下", "", "基础定时定量，操作简单，首次使用智能喂食器的入门选择。"),
    (12, "main", "PurrFeeder 智能喂食器 升级款", "PurrFeeder Smart Feeder Plus", 179, None, "images/product_1_silent.jpg", 1100, 12, "通用", "多宠", "3-5L", "已停产", "升级防潮粮仓与静音电机，兼顾单宠和多宠家庭。"),
    (13, "main", "PurrFeeder 智能喂食器 小型犬款", "PurrFeeder Smart Feeder Small Dog", 129, None, "images/product_1_dog.jpg", 1000, 13, "狗", "单宠", "3-5L", "仅限存量", "小颗粒出粮口，适合小型犬和幼犬。"),
    (14, "main", "PurrFeeder 智能喂食器 双猫款", "PurrFeeder Smart Feeder Twin Cat", 159, None, "images/product_1_cat.jpg", 900, 14, "猫", "多宠", "5L 以上", "", "双猫分碗与独立定量，解决抢食和偷吃问题。"),
    (15, "main", "PurrFeeder 智能喂食器 入门款", "PurrFeeder Smart Feeder Entry", 59, None, "images/product_1_cat.jpg", 800, 15, "通用", "单宠", "3L 以下", "", "入门价位，支持定时定量出粮，适合预算有限的新手。"),
    (16, "parts", "不锈钢双碗配件", "Stainless Steel Twin Bowl", 29, None, "images/product_2.png", 2600, 4, "通用", "多宠", "3L 以下", "多宠必备", "304 不锈钢双碗，可替换原装食盆，多宠分碗不抢食。"),
    (17, "parts", "陶瓷慢食碗", "Ceramic Slow Feeder Bowl", 19, None, "images/product_3.png", 2300, 8, "狗", "单宠", "3L 以下", "慢食护胃", "陶瓷慢食凸点设计，延长进食时间，减少狼吞虎咽。"),
    (18, "parts", "喂食器量杯勺", "Measuring Scoop", 9, None, "images/acc-scoop.png", 2100, 2, "通用", "单宠", "3L 以下", "", "精准取粮量勺，转换粮仓或日常补粮都不脏手。"),
    (19, "parts", "防潮干燥储粮桶", "Sealed Food Storage Bin", 19, None, "images/acc-bin.png", 1900, 6, "通用", "多宠", "3L 以下", "", "密封防潮储粮桶，搭配干燥剂保持粮食新鲜。"),
    (20, "parts", "清洁刷与量勺套装", "Cleaning Brush & Scoop Kit", 15, None, "images/product_4.png", 1500, 11, "通用", "单宠", "3L 以下", "", "拆洗喂食器的专用清洁刷与量勺套装。"),
    (21, "parts", "304 不锈钢食碗", "304 Stainless Steel Bowl", 12, None, "images/acc-bowl.png", 1300, 13, "猫", "单宠", "3L 以下", "", "食品级 304 不锈钢单碗，易清洗、不易滋生细菌。"),
    (22, "parts", "不锈钢双碗替换装", "Replacement Twin Bowl Set", 25, None, "images/product_2.png", 1100, 15, "通用", "多宠", "3L 以下", "", "双碗替换装，旧碗老化或想换新时直接替换。"),
    (23, "parts", "陶瓷碗替换装", "Replacement Ceramic Bowl", 15, None, "images/product_3.png", 900, 17, "狗", "多宠", "3L 以下", "", "陶瓷食盆替换装，重量更稳，不易被推动。"),
    (24, "consumables", "无谷全价猫粮 2kg", "Grain-free Cat Food 2kg", 39, None, "images/product_5.png", 3400, 5, "猫", "单宠", "3L 以下", "日常口粮", "无谷配方全价猫粮，颗粒大小适合搭配自动喂食器。"),
    (25, "consumables", "冻干混合狗粮 5kg", "Freeze-dried Dog Food 5kg", 55, None, "images/product_5.png", 2900, 9, "狗", "多宠", "5L 以上", "", "冻干搭配干粮，适口性好，大包装适合多狗家庭。"),
    (26, "consumables", "幼猫营养粮 1.5kg", "Kitten Nutrition Food 1.5kg", 24, None, "images/product_3.png", 2400, 12, "猫", "单宠", "3L 以下", "", "幼猫成长配方，小颗粒易咀嚼，营养均衡。"),
    (27, "consumables", "成犬低敏粮 3kg", "Adult Dog Hypoallergenic Food 3kg", 45, None, "images/product_5.png", 2000, 14, "狗", "多宠", "3-5L", "", "成犬低敏配方，减少常见过敏原，适合肠胃敏感的狗狗。"),
    (28, "consumables", "猫零食冻干 500g", "Freeze-dried Cat Treats 500g", 16, None, "images/product_5.png", 1700, 16, "猫", "多宠", "3L 以下", "", "纯肉冻干零食，可作训练奖励或拌粮增味。"),
    (29, "consumables", "犬用全价粮 1.5kg", "Complete Dog Food 1.5kg", 19, None, "images/product_3.png", 1400, 18, "狗", "单宠", "3L 以下", "", "犬用全价干粮，小包装方便尝试和日常搭配。"),
]


PRODUCT_I18N = {
    1: ("AI recognizes each pet and logs intake remotely; 5L double-sealed food bin, silent motor and anti-jam structure.", "Early bird", "Best Seller No.1 · Early Bird"),
    2: ("Low-noise motor and sound-absorbing structure, runs under 35 dB—ideal for bedrooms.", "", ""),
    3: ("Small-portion scheduled feeding with cat-ear design and single anti-scavenging bowl for single-cat homes.", "", ""),
    4: ("Larger outlet and wide twin bowls, suitable for medium dogs and fast eaters.", "", ""),
    5: ("Taller food bin and larger capacity—peace of mind for multi-pet homes or long trips.", "", ""),
    6: ("Compact body, apartment-friendly, ideal for a single cat or small dog.", "", ""),
    7: ("Large capacity with twin bowls, supports portioned meals for multiple pets.", "", ""),
    8: ("Stainless steel twin bowls reduce food guarding; ideal for two pets eating together.", "", ""),
    9: ("Lightweight body and quiet dispensing—easy to carry when moving or traveling.", "", ""),
    10: ("Flagship setup with weight logging, remote top-up feeding and multi-layer sealing.", "", ""),
    11: ("Basic scheduled portioning with simple operation—an entry choice for first-time smart feeder users.", "", ""),
    12: ("Upgraded moisture-proof food bin and silent motor for both single- and multi-pet homes.", "", ""),
    13: ("Small-kibble outlet, suitable for small dogs and puppies.", "", ""),
    14: ("Twin bowls and independent portioning for two cats—solves food guarding and stealing.", "", ""),
    15: ("Entry-level price with scheduled portion control—ideal for budget-conscious beginners.", "", ""),
    16: ("304 stainless steel twin bowls replace the original bowl; no more food guarding in multi-pet homes.", "", "Multi-pet essential"),
    17: ("Ceramic slow-feeder bumps extend mealtime and reduce gulping.", "", "Slow feeding"),
    18: ("Precise scoop; keep your hands clean when refilling or switching the food bin.", "", ""),
    19: ("Sealed moisture-proof food storage bin; pair with desiccant to keep kibble fresh.", "", ""),
    20: ("Dedicated cleaning brush and scoop kit for taking apart and washing the feeder.", "", ""),
    21: ("Food-grade 304 stainless steel single bowl—easy to clean and resistant to bacteria.", "", ""),
    22: ("Twin-bowl replacement set—swap directly when old bowls wear out or you want a fresh look.", "", ""),
    23: ("Ceramic bowl replacement—heavier and more stable, hard to push around.", "", ""),
    24: ("Grain-free complete cat food; kibble size fits automatic feeders.", "", "Daily kibble"),
    25: ("Freeze-dried pieces mixed with dry kibble; great palatability, bulk pack for multi-dog homes.", "", ""),
    26: ("Kitten growth formula with small, easy-to-chew kibble and balanced nutrition.", "", ""),
    27: ("Adult dog hypoallergenic formula reduces common allergens—suitable for sensitive stomachs.", "", ""),
    28: ("Pure meat freeze-dried treats for training rewards or as a meal topper.", "", ""),
    29: ("Complete dry dog food in a handy small pack for trying and daily mixing.", "", ""),
}

# 商品 1（旗舰主机）的三条深度体验评论；其余 28 个商品各配两条专属评论，见 PRODUCT_REVIEWS。
REVIEW_I18N_TEXT = {
    "三只猫一直不知道谁吃得多，装了两周终于抓到元凶——橘猫每天偷偷加餐两次。现在按体重分配，胖的那只已经瘦了 0.4kg。": (
        "With three British Shorthairs I never knew who ate how much. Two weeks after installing it, I finally caught the culprit—the orange cat was sneaking two extra meals a day. Now portions are split by weight and the chubby one has lost 0.4 kg.",
        "3 British Shorthairs · Shanghai",
    ),
    "出差一周最放心这台。每天手机上看谁吃了、吃了几克，粮快没了会提醒，回来猫一点没瘦，碗里也没结块。": (
        "Safest week-long business trip ever. I could check on my phone who ate and how many grams, got a low-food alert, and came home to cats that hadn't lost weight and a bowl with no clumps.",
        "2 Ragdolls · Xiamen",
    ),
    "密封做得很扎实，以前粮放半个月就有味道，现在一个月还是脆的。出粮声音很小，半夜不会被吵醒。": (
        "The sealing is solid—kibble used to smell after half a month, now it's still crisp after a month. Dispensing is very quiet; no more waking up at midnight.",
        "1 Maine Coon · Hangzhou",
    ),
}

REVIEW_AUTHOR_EN = {
    "陈小姐": "Ms. Chen",
    "林先生": "Mr. Lin",
    "周女士": "Ms. Zhou",
    "王女士": "Ms. Wang",
    "李先生": "Mr. Li",
    "张女士": "Ms. Zhang",
    "赵女士": "Ms. Zhao",
    "刘先生": "Mr. Liu",
    "杨先生": "Mr. Yang",
    "孙先生": "Mr. Sun",
    "高先生": "Mr. Gao",
    "何女士": "Ms. He",
    "郑女士": "Ms. Zheng",
    "吴先生": "Mr. Wu",
    "黄先生": "Mr. Huang",
    "林女士": "Ms. Lin",
    "孙女士": "Ms. Sun",
    "马先生": "Mr. Ma",
}

# 评论作者档案：头像字、中文地区、英文地区
REVIEW_AUTHORS = {
    "王女士": ("王", "加州 · 美国", "California · USA"),
    "李先生": ("李", "安大略省 · 加拿大", "Ontario · Canada"),
    "张女士": ("张", "得克萨斯州 · 美国", "Texas · USA"),
    "刘先生": ("刘", "不列颠哥伦比亚 · 加拿大", "British Columbia · Canada"),
    "杨先生": ("杨", "新南威尔士 · 澳大利亚", "New South Wales · Australia"),
    "赵女士": ("赵", "伦敦 · 英国", "London · UK"),
    "黄先生": ("黄", "新加坡", "Singapore"),
    "周女士": ("周", "多伦多 · 加拿大", "Toronto · Canada"),
    "吴先生": ("吴", "悉尼 · 澳大利亚", "Sydney · Australia"),
    "郑女士": ("郑", "加州 · 美国", "California · USA"),
    "孙先生": ("孙", "安大略省 · 加拿大", "Ontario · Canada"),
    "何女士": ("何", "巴黎 · 法国", "Paris · France"),
    "高先生": ("高", "墨尔本 · 澳大利亚", "Melbourne · Australia"),
    "林女士": ("林", "东京 · 日本", "Tokyo · Japan"),
    "马先生": ("马", "多伦多 · 加拿大", "Toronto · Canada"),
    "孙女士": ("孙", "温哥华 · 加拿大", "Vancouver · Canada"),
}

# 每个商品两条专属评论：(作者, 星级, 中文内容, 英文内容)；第 1 条为精选，会参与首页「热门评论」。
# 文案均结合该商品自身卖点撰写，避免多个商品出现一模一样的评论。
PRODUCT_REVIEWS = {
    2: [
        ("张女士", 5, "放在卧室用了两周，半夜出粮几乎听不到声音，浅眠也不怕被吵醒。",
         "Two weeks in the bedroom—night dispensing is nearly silent and never wakes me up."),
        ("李先生", 4, "两只猫听到轻微的出粮声就会跑过来，机器本身很安静，不会吵到楼下。",
         "Both cats trot over at the soft dispensing sound, while the machine itself stays quiet enough not to disturb downstairs."),
    ],
    3: [
        ("赵女士", 5, "家里橘猫胃口小，小份量一次出 5g 刚刚好，猫耳造型放客厅很好看。",
         "My orange cat eats little, so 5 g portions are just right—and the cat-ear design looks great in the living room."),
        ("孙先生", 4, "给闺女养的小猫买的，单碗防抢食真的有用，不会再把头埋进粮堆里猛吃。",
         "Bought it for my daughter's kitten—the anti-gorging bowl really works and she no longer buries her head in the kibble."),
    ],
    4: [
        ("高先生", 5, "中型犬终于不会被卡粮了，加大出粮口很顺，宽体双碗喝水吃粮都够用。",
         "Finally no jams for my medium dog: the wider outlet flows smoothly and the wide twin bowls hold both meals and water."),
        ("何女士", 4, "我家拉布拉多吃饭特别急，换了宽口这台之后出粮速度刚好，不会呛着。",
         "My Lab gulps his food; with the wider outlet the pace is just right and he no longer chokes."),
    ],
    5: [
        ("刘先生", 5, "五只猫的家庭，加高粮仓装满能吃一周多，出门旅行也不担心它们断粮。",
         "With five cats, the taller bin lasts more than a week per fill—no worry about them running out while we travel."),
        ("郑女士", 4, "多宠家庭闭眼入，一次加满，两只猫加一只小狗吃了十天都还有剩。",
         "A no-brainer for multi-pet homes—one full fill lasted ten days for two cats and a small dog with food to spare."),
    ],
    6: [
        ("杨先生", 5, "租房空间小，迷你版放在冰箱旁边一点不占地，出粮量对猫来说很合适。",
         "Our rental is tiny; the mini fits beside the fridge without taking space, and the portions suit my cat."),
        ("吴先生", 4, "住公寓养了只比熊，机身窄不占地，放玄关柜上正合适，定时出粮也准。",
         "In an apartment with a Bichon: the narrow body sits neatly on the entryway cabinet, and timed portions are accurate."),
    ],
    7: [
        ("张女士", 5, "三只狗分两个碗吃，Pro 的双碗分餐很省心，大容量一天补一次粮就够了。",
         "Three dogs share two bowls; the Pro's split feeding is hassle-free and the big bin needs just one refill a day."),
        ("周女士", 5, "比想象中能装，两只猫加一只柯基，一周只加一次粮，App 记录也很清楚。",
         "Holds more than I expected—two cats and a corgi, one refill a week, and the app log is clear."),
    ],
    8: [
        ("黄先生", 5, "两只金毛之前总抢一个碗，换了这个不锈钢双碗，各吃各的不打架了。",
         "My two Goldens used to fight over one bowl; with the stainless twin bowls they eat side by side in peace."),
        ("赵女士", 4, "双碗同时出粮很均匀，两只狗差不多同时吃完，再也不用守在旁边拉架。",
         "Both bowls dispense evenly, so the dogs finish at about the same time and I no longer referee dinner."),
    ],
    9: [
        ("吴先生", 5, "周末带猫回爸妈家，直接塞进后备箱，很轻，到了插电就能用，出粮也安静。",
         "Weekend trips to my parents: it slips into the trunk, is lightweight, and works quietly as soon as it's plugged in."),
        ("高先生", 4, "整机比旧款轻了不少，洗粮仓的时候单手就能拎起来，搬家带走也方便。",
         "Much lighter than my old model—I lift the bin one-handed to wash it, and moving it is easy."),
    ],
    10: [
        ("李先生", 5, "称重记录和远程补喂太实用了，加班晚回家在 App 点一下就能给猫加顿夜宵。",
         "Weight logs and remote top-up are so useful—when I work late, one tap in the app gives the cats a midnight snack."),
        ("何女士", 5, "密封比老款更严实，粮放了三周还是脆的，出差时远程加餐特别安心。",
         "The seals are tighter than the old model—kibble stays crisp after three weeks, and remote feeding is a lifesaver on business trips."),
    ],
    11: [
        ("孙先生", 4, "父母家养了只柴犬，基础版按键大、设置简单，教了一遍老人就会用了。",
         "A Shiba at my parents' place: the Basic has big buttons and simple setup—my parents got it after one lesson."),
        ("杨先生", 4, "功能不花哨但定时定量很稳，小型犬吃早晚两顿，定好时间就不用管了。",
         "No frills, but scheduled portions are reliable—my small dog's two meals run on autopilot once set."),
    ],
    12: [
        ("郑女士", 5, "升级的防潮粮仓很给力，我们这边靠海潮气重，粮放十天依然酥脆。",
         "The upgraded moisture-proof bin is great—we live by the coast and the kibble is still crisp after ten days."),
        ("刘先生", 4, "电机比朋友家旧款安静很多，两只猫围着机器吃也不受影响。",
         "The motor is far quieter than my friend's older model; even with both cats by the machine it stays calm."),
    ],
    13: [
        ("林女士", 5, "小颗粒出粮口不会再卡住了，家里腊肠犬的小颗粒狗粮出得很顺，吃得也香。",
         "The small-kibble outlet never jams—my Dachshund's food flows smoothly and she eats it up every time."),
        ("黄先生", 4, "刚断奶的小狗也能用，出粮口小，不会一次倒出一大堆把它吓到。",
         "Works for our newly weaned puppy: the small outlet means no avalanche of kibble to scare him."),
    ],
    14: [
        ("赵女士", 5, "两只猫终于不用隔开喂了，左右碗独立定量，胖的少吃瘦的多吃可以自己设。",
         "My two cats no longer eat behind closed doors—each bowl portions independently, so the thin one gets more and the chubby one gets less."),
        ("周女士", 5, "老大以前总是偷吃小的那份，双猫款两个碗分开出粮后，这种问题再也没有了。",
         "The older cat used to steal the kitten's share; since each bowl dispenses separately, that's over."),
    ],
    15: [
        ("吴先生", 4, "第一台喂食器不想花太多，入门款完全够用，定时定量很准，性价比很高。",
         "Didn't want to spend much on a first feeder; the entry model does the job with accurate portions and great value."),
        ("孙女士", 4, "学生党养猫预算有限，这台该有的功能都有，出门上课也不怕猫饿着。",
         "A student budget—this one has everything I need and I never worry my cat goes hungry during class."),
    ],
    16: [
        ("刘先生", 5, "原装碗换成这对 304 不锈钢双碗后，两只猫各占一边，抢食明显少了。",
         "Swapping the stock bowl for these 304 stainless twin bowls gave each cat a side—far less food guarding."),
        ("林女士", 4, "不锈钢很厚实，没有异味，拆下来洗也方便，装回机器卡得很稳。",
         "The steel is thick with no smell, washes easily, and clicks back onto the machine firmly."),
    ],
    17: [
        ("张女士", 5, "陶瓷慢食碗的凸点设计很聪明，狗一顿饭从两分钟变成七分钟，吃完还舔碗。",
         "The ceramic bumps are clever—dinner went from two minutes to seven, and he still licks the bowl clean."),
        ("高先生", 4, "比我以前买的塑料慢食碗重得多，狗推不动，也不会打翻，洗起来也省事。",
         "Much heavier than the plastic slow bowl I had—my dog can't push or tip it, and cleanup is easy."),
    ],
    18: [
        ("郑女士", 4, "量杯刻度很清楚，一勺正好是一天两顿的量，就是只有半勺和整勺两档刻度，想精确到克还得自己估，整体还算实用。",
         "The markings are clear—one scoop is exactly two meals—but it only marks half and full scoops, so anything finer has to be eyeballed; still practical overall."),
        ("杨先生", 4, "十几块的小东西意外好用，手柄长，伸进粮袋底下舀粮也不会弄脏手腕。",
         "A cheap little gadget that's surprisingly handy: the long handle reaches the bottom of the bag without dirtying my wrists."),
    ],
    19: [
        ("黄先生", 5, "新加坡天天潮湿，把半袋猫粮倒进储粮桶，加两包干燥剂，一周后还是脆的。",
         "Singapore is humid year-round; half a bag of kibble in the bin with two desiccant packs is still crisp a week later."),
        ("赵女士", 4, "密封圈很紧，装满粮也不会有柜子里的怪味，桶身还能叠放两个省空间。",
         "The seal is tight—no funky smell in the cupboard even when full—and two bins stack to save space."),
    ],
    20: [
        ("孙先生", 5, "专用刷的细头正好伸进出粮口，缝隙里的残渣和小油垢都能刷出来。",
         "The narrow brush head reaches right into the dispensing chute and clears out crumbs and greasy residue."),
        ("何女士", 4, "拆洗喂食器的三件套很齐全，量勺还能当刮勺用，用完挂起来也不占地方。",
         "The three-piece kit has everything for a full teardown; the scoop doubles as a scraper and hangs out of the way."),
    ],
    21: [
        ("周女士", 5, "单碗替换很方便，食品级 304 没有塑料味，猫吃湿粮后一冲就干净。",
         "Easy single-bowl swap: the food-grade 304 has no plastic taste and rinses clean after wet food."),
        ("吴先生", 4, "碗沿圆润不割嘴，我家猫不怕胡子被碰到，喝水也换成这个碗了。",
         "The rounded rim doesn't scrape his mouth—my cat no longer shies away, and I use it for water too."),
    ],
    22: [
        ("郑女士", 5, "用了大半年的双碗边上有划痕，直接买替换装换上，严丝合缝跟新机一样。",
         "After half a year the old twin bowls were scratched; the replacement set fits seamlessly and looks brand new."),
        ("马先生", 4, "替换装和原装的尺寸一模一样，卡扣一按就装好，两只狗轮流吃也不串味。",
         "The replacements match the originals exactly—clicks in with one press and no lingering smell between the two dogs' turns."),
    ],
    23: [
        ("杨先生", 5, "陶瓷碗比塑料碗重，狗吃饭拱来拱去碗也不会满屋跑，替换装价格也实惠。",
         "Ceramic is heavier than plastic—no more bowls skidding across the floor while my dog roots around, and the price is fair."),
        ("孙女士", 4, "家里两个陶瓷碗被摔了一个，买这个替换装正好配对，釉面光滑好清洗。",
         "One of our ceramic bowls broke; this replacement made a matching pair again, with a smooth, easy-to-wash glaze."),
    ],
    24: [
        ("王女士", 5, "无谷配方吃了一段时间软便少了，颗粒大小和喂食器出粮口刚好匹配。",
         "On this grain-free formula her stomach settled down, and the kibble size fits the feeder outlet perfectly."),
        ("李先生", 4, "2kg 一袋正好装满粮仓，颗粒不碎也不起粉，粮碗底都没什么渣。",
         "One 2 kg bag fills the bin neatly—barely any broken pieces or dust at the bottom of the bowl."),
    ],
    25: [
        ("马先生", 5, "里面冻干块挺多的，挑食的萨摩耶现在一到饭点就守着喂食器，5kg 大袋两只狗能吃半个月。",
         "Plenty of freeze-dried pieces—my picky Samoyed now waits by the feeder at mealtime, and the 5 kg bag lasts two dogs half a month."),
        ("赵女士", 4, "冻干和干粮混得很均匀，倒进粮仓没有结块，两只狗吃完毛色看着都亮了些。",
         "The freeze-dried bits are evenly mixed, no clumps in the bin, and both dogs' coats look shinier."),
    ],
    26: [
        ("黄先生", 4, "两个多月的小猫咬得动，颗粒很小，便便也成型，就是泡温水化开得比较慢，得提前十分钟泡。",
         "Our two-month-old kitten chews it easily—tiny kibble and solid stools—but it dissolves slowly in warm water, so I have to soak it ten minutes ahead."),
        ("周女士", 5, "刚接回家的小奶猫一直吃这款，1.5kg 吃完一袋明显重了一圈，毛也顺滑。",
         "Our newly adopted kitten has been on this since day one; after one 1.5 kg bag she's visibly heavier with a silky coat."),
    ],
    27: [
        ("张女士", 5, "家里柯基肠胃敏感，一换粮就软便，换成低敏配方后两周肚子就稳定了。",
         "My Corgi has a sensitive gut and gets loose stools with any new food; two weeks on this hypoallergenic formula settled things."),
        ("高先生", 4, "配料表干净，没有乱七八糟的添加，两只成犬吃了没出现挠痒过敏的情况。",
         "Clean ingredient list with nothing odd—neither adult dog has shown any itching or allergies."),
    ],
    28: [
        ("杨先生", 5, "纯肉冻干掰开能看到肉丝，拿来做训练奖励，两只猫坐下握手学得飞快。",
         "Pure meat—you can see the fibers when you break it—and my two cats learned sit and shake in no time as treats."),
        ("何女士", 4, "捏碎撒在猫粮上，挑食的那只立刻埋头吃光，500g 一大袋能吃很久。",
         "Crumbled over kibble, even my picky eater dives right in—the 500 g bag lasts ages."),
    ],
    29: [
        ("孙先生", 5, "1.5kg 小包装正好先给狗试试，颗粒大小适合小狗嚼，吃完没有泪痕和异味。",
         "The 1.5 kg pack is perfect for trying first—the kibble size suits my small dog and no tear stains or bad breath."),
        ("林女士", 4, "小包装方便囤，日期很新鲜，拌着喂食器出的粮一起喂，狗碗每天舔得干干净净。",
         "Handy small packs with fresh dates—paired with the feeder's portions, the bowl gets licked clean daily."),
    ],
}

for _author, _rating, _text, _text_en in (rv for rows in PRODUCT_REVIEWS.values() for rv in rows):
    REVIEW_I18N_TEXT[_text] = (_text_en, REVIEW_AUTHORS[_author][2])

COLOR_EN = {
    "深青绿": "Deep Teal",
    "白色": "White",
}

BANNER_DEFAULT_I18N = {
    "多宠家庭，\n终于知道每只吃了多少": ("Multi-pet home,\nfinally know how much each one eats", "AI recognizes each pet,\nlogs intake remotely"),
}


def build_products():
    products = []
    for (pid, cat, name, name_en, price, origin, img, sales, newest, pet, multi, cap, tag, desc) in _RAW_PRODUCTS:
        rating = 4.9 if pid == 1 else round(4.7 + (pid % 3) * 0.1, 1)
        badge = "早鸟价" if pid == 1 else ""
        desc_en, badge_en, tag_en = PRODUCT_I18N.get(pid, ("", "", ""))
        featured = 1 if pid in (1, 16, 17, 24) else 0
        addon = 1 if pid in (16, 18, 19) else 0
        products.append({
            "id": pid, "category": cat, "name": name, "name_en": name_en,
            "price": float(price), "origin_price": origin, "img": img,
            "sales": sales, "newest": newest, "pet": pet, "multi": multi, "cap": cap,
            "rating": rating, "badge": badge, "tag": tag, "description": desc,
            "description_en": desc_en, "badge_en": badge_en, "tag_en": tag_en,
            "stock": int(_PRODUCT_STOCK.get(pid, 100)), "is_featured": featured, "is_addon": addon,
            "on_shelf": 0 if pid in _PRODUCT_OFF_SHELF else 1,
        })
    return products


PRODUCT_IMAGES = [
    (1, "images/detail-hero.png", "PurrFeeder 智能喂食器 标准款场景图", 1),
    (1, "images/image@1x (9).png", "PurrFeeder 智能喂食器 标准款近景图", 2),
    (1, "images/detail-demo.png", "防卡粮慢动作演示", 3),
]

PRODUCT_1_VARIANTS = [
    # color, size, label, sku, price, stock, default
    ("深青绿", "3L", "深青绿 · 3L", "PF-01-GREEN-3L", 89.0, 120, 1),
    ("深青绿", "6L", "深青绿 · 6L", "PF-01-GREEN-6L", 89.0, 80, 0),
    ("白色", "3L", "白色 · 3L", "PF-01-WHITE-3L", 89.0, 60, 0),
    ("白色", "6L", "白色 · 6L", "PF-01-WHITE-6L", 89.0, 45, 0),
]

PRODUCT_1_REVIEWS = [
    ("陈小姐", "陈", "三只英短 · 上海", 5, "三只猫一直不知道谁吃得多，装了两周终于抓到元凶——橘猫每天偷偷加餐两次。现在按体重分配，胖的那只已经瘦了 0.4kg。", "已购 3L 深青绿", 1),
    ("林先生", "林", "两只布偶 · 厦门", 4, "出差一周最放心这台。每天手机上看谁吃了、吃了几克，粮快没了会提醒，回来猫一点没瘦，碗里也没结块。", "已购 6L 白色", 0),
    ("周女士", "周", "一只缅因 · 杭州", 5, "密封做得很扎实，以前粮放半个月就有味道，现在一个月还是脆的。出粮声音很小，半夜不会被吵醒。", "已购 3L 白色", 0),
]

# 评论插入顺序：把主机 / 配件 / 耗材交错排列，最后 6 个商品依次是
# 26 幼猫粮、18 量杯勺、6 迷你版、25 冻干狗粮、17 陶瓷慢食碗、5 大容量款，
# 首页「热门评论」按 id 倒序取 6 条（5、17、25、6、18、26）时内容、作者、品类都不重复。
REVIEW_INSERT_ORDER = [
    2, 3, 4, 7, 8, 9, 10, 11, 12, 13, 14, 15,
    16, 19, 20, 21, 22, 23,
    24, 27, 28, 29,
    26, 18, 6, 25, 17, 5,
]

COUPONS = [
    ("PURR10", "percent", 10, "PURR10（9 折）", 0, 1, 0, 0),
    ("WELCOME", "fixed", 20, "WELCOME（立减 $20）", 0, 1, 0, 0),
]


def build_reviews() -> list[tuple]:
    """初始种子评论（59 条）：商品 1 三条精选 + 其余 28 个商品各两条专属评论（含英文展示字段）。"""
    review_rows = []
    for author, avatar, location, rating, text, variant_label, featured in PRODUCT_1_REVIEWS:
        text_en, location_en = REVIEW_I18N_TEXT.get(text, (text, location))
        review_rows.append((1, author, avatar, location, rating, text, variant_label, featured, text_en, location_en))
    for pid in REVIEW_INSERT_ORDER:
        for i, (author, rating, text, text_en) in enumerate(PRODUCT_REVIEWS[pid]):
            avatar, location, location_en = REVIEW_AUTHORS[author]
            review_rows.append((
                pid, author, avatar, location, rating, text, "", 1 if i == 0 else 0,
                text_en, location_en,
            ))
    return review_rows


def backfill_i18n_columns(conn) -> None:
    """幂等回填已有数据库的英文字段（只更新空值，不覆盖管理员自定义内容）。"""
    for p in build_products():
        conn.execute(
            """UPDATE products
               SET description_en = ?, badge_en = ?, tag_en = ?
               WHERE id = ? AND description_en = ''""",
            (p["description_en"], p["badge_en"], p["tag_en"], p["id"]),
        )
    for text, (text_en, location_en) in REVIEW_I18N_TEXT.items():
        conn.execute(
            "UPDATE reviews SET text_en = ?, location_en = ? WHERE text = ? AND text_en = ''",
            (text_en, location_en, text),
        )
    for title, (title_en, subtitle_en) in BANNER_DEFAULT_I18N.items():
        conn.execute(
            """UPDATE banners SET title_en = ?, subtitle_en = ?
               WHERE title = ? AND (title_en IS NULL OR title_en = '')""",
            (title_en, subtitle_en, title),
        )


def ensure_site_content(db) -> None:
    """幂等写入站点内容表（faqs、shipping_methods）：只在表为空时插入，不改动管理员已维护的数据。

    - faqs：9 条常见问题，中英文案取自 i18n 词典的 support_faq1..9 键，分类与 support 页筛选栏一致。
    - shipping_methods：5 条配送方式（北美直邮/海外仓 × 美国/加拿大 + 其他地区到货通知），
      与政策页、FAQ 中已有的时效/运费/关税口径保持一致。
    """
    from .i18n import get_text

    if db.execute("SELECT COUNT(*) AS n FROM faqs").fetchone()["n"] == 0:
        zh, en = get_text("zh"), get_text("en")
        rows = []
        for i, cat in enumerate(FAQ_CATEGORIES, start=1):
            rows.append((
                cat,
                zh[f"support_faq{i}_q"], en.get(f"support_faq{i}_q") or zh[f"support_faq{i}_q"],
                zh[f"support_faq{i}_a"], en.get(f"support_faq{i}_a") or zh[f"support_faq{i}_a"],
                i,
            ))
        db.executemany(
            """INSERT INTO faqs(category, question, question_en, answer, answer_en, sort_order)
               VALUES (?, ?, ?, ?, ?, ?)""",
            rows,
        )
    if db.execute("SELECT COUNT(*) AS n FROM shipping_methods").fetchone()["n"] == 0:
        db.executemany(
            """INSERT INTO shipping_methods
               (code, method, method_en, eta, eta_en, fee, fee_en, duty, duty_en, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            SHIPPING_METHODS,
        )


# 与 support 页筛选栏 data-filter 一一对应：orders×2、shipping×2、returns×2、product×3
FAQ_CATEGORIES = [
    "orders", "orders", "shipping", "shipping", "returns", "returns", "product", "product", "product",
]

# 配送方式（政策页「配送与物流」表格的数据源）
SHIPPING_METHODS = [
    ("direct_us", "北美直邮 · 美国", "Direct from North America · US", "5–7 个工作日", "5–7 business days",
     "$0.00（包邮）", "$0.00 (free)", "关税以目的地政策为准", "Duties follow destination rules", 1),
    ("direct_ca", "北美直邮 · 加拿大", "Direct from North America · Canada", "5–7 个工作日", "5–7 business days",
     "$0.00（包邮）", "$0.00 (free)", "关税以目的地政策为准", "Duties follow destination rules", 2),
    ("warehouse_us", "海外仓发货 · 美国", "Overseas warehouse · US", "2–3 个工作日", "2–3 business days",
     "免费", "Free", "无关税", "No duties", 3),
    ("warehouse_ca", "海外仓发货 · 加拿大", "Overseas warehouse · Canada", "2–3 个工作日", "2–3 business days",
     "免费", "Free", "无关税", "No duties", 4),
    ("other", "其他国家或地区", "Other countries & regions", "暂不支持直邮", "Direct shipping not available yet",
     "—", "—", "可联系客服登记到货通知", "Contact support to join the restock list", 5),
]


def seed_database(db) -> None:
    """Insert seed data into an empty database connection."""
    if db.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]:
        return

    db.executemany(
        "INSERT INTO categories(slug, name, name_en, sort_order) VALUES (?, ?, ?, ?)",
        CATEGORIES,
    )
    products = build_products()
    product_rows = [
        (
            p["id"], p["category"], p["name"], p["name_en"], p["price"], p["origin_price"],
            p["img"], p["sales"], p["newest"], p["pet"], p["multi"], p["cap"], p["rating"],
            p["badge"], p["tag"], p["description"], p["description_en"], p["badge_en"], p["tag_en"],
            p["stock"], p["is_featured"], p["is_addon"], p.get("on_shelf", 1),
        )
        for p in products
    ]
    db.executemany(
        """INSERT INTO products
           (id, category, name, name_en, price, origin_price, img, sales, newest,
            pet, multi, cap, rating, badge, tag, description,
            description_en, badge_en, tag_en, stock, is_featured, is_addon, on_shelf)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        product_rows,
    )

    image_rows = list(PRODUCT_IMAGES)
    for p in products:
        if p["id"] != 1:
            image_rows.append((p["id"], p["img"], p["name"], 1))
    db.executemany(
        "INSERT INTO product_images(product_id, url, alt, sort_order) VALUES (?, ?, ?, ?)",
        image_rows,
    )

    variant_rows = []
    for p in products:
        if p["id"] == 1:
            for color, size, label, sku, price, stock, is_default in PRODUCT_1_VARIANTS:
                variant_rows.append((1, color, size, label, sku, price, stock, is_default))
        else:
            variant_rows.append((p["id"], "", "", "", f"PF-{p['id']:03d}", p["price"], p["stock"], 1))
    db.executemany(
        """INSERT INTO product_variants(product_id, color, size, label, sku, price, stock, is_default)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        variant_rows,
    )

    review_rows = build_reviews()
    db.executemany(
        """INSERT INTO reviews(product_id, author, avatar, location, rating, text, variant_label, is_featured, text_en, location_en)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        review_rows,
    )

    db.executemany(
        """INSERT INTO coupons(code, type, value, label, min_subtotal, active, max_uses, used_count)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        COUPONS,
    )

    admin_password = os.environ.get("PURRFEEDER_ADMIN_PASSWORD") or "123456"
    db.execute(
        """INSERT INTO users(username, name, email, password_hash, is_admin)
           VALUES (?, ?, ?, ?, 1)""",
        ("admin", "管理员", "admin@purrfeeder.com", generate_password_hash(admin_password)),
    )
    db.commit()