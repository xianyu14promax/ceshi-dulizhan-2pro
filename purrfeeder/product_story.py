"""29 个商品的中英双语详情页文案与 story 配图清单（数据驱动，不写模板文件）。

每个商品的结构：
    eyebrow / tagline / summary / stats / highlights / showcase / specs / box / faq / scene_tags / alts
- showcase 里的 img 用 static/images/story/ 下的场景图与细节图（p01–p29 每款两张，4:3）。
- 未收录的新商品由 get_product_story() 依据数据库字段生成通用降级内容，不会 500。
"""
from __future__ import annotations

import copy
import re

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# 详情区图标（内联 SVG 路径，配色用 currentColor，模板里设置 --ink / --coral）
STORY_ICONS: dict[str, str] = {
    "ai": '<path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2"/><circle cx="9" cy="10" r="1.2"/><circle cx="15" cy="10" r="1.2"/><path d="M8.5 15.2c1 .9 2.1 1.3 3.5 1.3s2.5-.4 3.5-1.3"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/>',
    "seal": '<path d="M12 3l7 3v5.5c0 4.3-2.9 7.6-7 9.5-4.1-1.9-7-5.2-7-9.5V6l7-3z"/><path d="M8.8 12.2l2.2 2.2 4.2-4.4"/>',
    "clean": '<path d="M12 3s6 6.4 6 10.4a6 6 0 0 1-12 0C6 9.4 12 3 12 3z"/><path d="M9.5 14.5a2.5 2.5 0 0 0 2.5 2.5"/>',
    "leaf": '<path d="M5 19c0-7.5 5.5-12.5 14-13 0 8-5 13-13 13z"/><path d="M5 19c2.8-3.8 6-6 10-8"/>',
    "mute": '<path d="M4 9.5v5h3.5L12 18V6L7.5 9.5H4z"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>',
    "feather": '<path d="M20 4c-6.5 0-12 4-12 11l-3 5"/><path d="M8 15h7M14 9.5H9.5"/>',
    "bowl": '<path d="M3 11h18c0 4.4-4 7.5-9 7.5S3 15.4 3 11z"/><path d="M8 18.5h8"/><path d="M8.5 8c0-1 .8-1.7.8-2.6M12.5 8c0-1 .8-1.7.8-2.6M16.5 8c0-1 .8-1.7.8-2.6"/>',
    "weight": '<rect x="5" y="4" width="14" height="16" rx="2.5"/><path d="M9 9.5a3 3 0 1 0 6 0"/><path d="M12 9.5l1.6-1.8"/>',
    "scale": '<path d="M12 4v3M6 20h12"/><path d="M4 9h16l-2.5 7.5h-11L4 9z"/><circle cx="12" cy="12" r="1.2"/>',
    "shield": '<path d="M12 3l7.5 2.8v6c0 4.6-3.2 7.9-7.5 9.2-4.3-1.3-7.5-4.6-7.5-9.2v-6L12 3z"/><path d="M8.8 12.2l2.2 2.2 4.2-4.4"/>',
    "drop": '<path d="M12 3.5s5.5 6 5.5 9.5a5.5 5.5 0 0 1-11 0c0-3.5 5.5-9.5 5.5-9.5z"/>',
    "sparkle": '<path d="M12 3.5l1.8 4.9 4.9 1.8-4.9 1.8L12 16.9l-1.8-4.9-4.9-1.8 4.9-1.8L12 3.5z"/><path d="M18.5 15.5l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8.8-2z"/>',
    "paw": '<circle cx="7" cy="9" r="1.6"/><circle cx="10.8" cy="6.2" r="1.6"/><circle cx="15" cy="7.2" r="1.6"/><circle cx="17.6" cy="10.6" r="1.5"/><path d="M7.3 15.6c0-2.4 2.2-4.4 5-4.4s5 2 5 4.4c0 2-1.7 3.2-3.4 3.2-.8 0-1.1-.4-1.6-.4s-.8.4-1.6.4c-1.7 0-3.4-1.2-3.4-3.2z"/>',
    "brush": '<path d="M14.5 4l5.5 5.5-8.6 8.6-4.2 1.2 1.2-4.2L14.5 4z"/><path d="M4 19.5h6"/>',
    "box": '<path d="M3 8l9-4 9 4v8l-9 4-9-4V8z"/><path d="M3 8l9 4 9-4M12 12v8"/>',
    "temp": '<path d="M10 4a2 2 0 0 1 4 0v8.6a4 4 0 1 1-4 0V4z"/><path d="M12 8v7"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="9.5" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
    "truck": '<path d="M3 6.5h11v10H3z"/><path d="M14 9.5h3.8l3.2 3.2v3.8H14z"/><circle cx="7" cy="17.5" r="1.6"/><circle cx="17" cy="17.5" r="1.6"/>',
    "heart": '<path d="M12 19.5s-7-4.3-7-9.5a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.2-7 9.5-7 9.5z"/>',
    "scoop": '<path d="M5.5 8.5a4 4 0 1 1 8 0c0 2-1.8 3.4-4 3.4s-4-1.4-4-3.4z"/><path d="M9.5 12v8.5"/>',
    "power": '<path d="M13 2.5L5 13.5h6l-1 8 8-11h-6l1-8z"/>',
    "cat": '<path d="M5 9l1.5-4L10 7h4l3.5-2L19 9v5.5c0 3.2-2.8 5.5-7 5.5s-7-2.3-7-5.5V9z"/><circle cx="9.5" cy="12" r=".9"/><circle cx="14.5" cy="12" r=".9"/><path d="M10.5 15c.6.5 1.1.7 1.5.7s.9-.2 1.5-.7"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/>',
    "bone": '<path d="M17 10c.7-.7 1.69 0 2.5 0a2.5 2.5 0 1 0 0-5 .5.5 0 0 1-.5-.5 2.5 2.5 0 1 0-5 0c0 .81.7 1.8 0 2.5l-7 7c-.7.7-1.69 0-2.5 0a2.5 2.5 0 0 0 0 5c.28 0 .5.22.5.5a2.5 2.5 0 1 0 5 0c0-.81-.7-1.8 0-2.5l7-7z"/>',
}

STORY: dict[int, dict[str, dict]] = {

    # ------------------------------------------------------------------ 1 标准款
    1: {
        "zh": {
            "eyebrow": "旗舰标准款 · AI 多宠识别",
            "tagline": "多宠家庭，终于知道每只吃了多少",
            "summary": "一台机器看懂每只猫狗的饭量：AI 逐餐识别面孔，记录每只吃了多少；5L 双重密封粮仓、静音电机与防卡粮结构，出差加班都放心。",
            "stats": [("5L+", "双重密封粮仓"), ("Wi-Fi 2.4G", "远程管理"), ("<35dB", "静音出粮")],
            "highlights": [
                {"icon": "ai", "title": "AI 识别每只宠物", "desc": "逐餐识别面孔，分别记录每只宠物的进食克数。"},
                {"icon": "clock", "title": "定时定量出粮", "desc": "按体重和餐次排好计划，到点自动出粮。"},
                {"icon": "seal", "title": "5L 双重密封粮仓", "desc": "双层密封圈锁住新鲜，粮放一个月依旧酥脆。"},
                {"icon": "clean", "title": "一键拆卸清洗", "desc": "粮仓与不锈钢碗可拆下冲洗，也支持洗碗机。"},
            ],
            "showcase": [
                {"img": "images/story/p01-detail.jpg", "tag": "细节 01", "title": "看得见的出粮结构",
                 "desc": "镜头、出粮口与密封盖层层配合，每一份粮都按计划落进碗里。",
                 "bullets": ["红外感应确认碗位，粮仓快空或出粮异常会推送提醒", "螺旋低速推进，颗粒完整不碎裂、不卡粮", "304 不锈钢食盆，拆下就能水洗"]},
                {"img": "images/story/p01-scene.jpg", "tag": "场景 02", "title": "客厅里的两台小饭桌",
                 "desc": "橘猫和小型犬同住也能各吃各的份，谁偷偷加餐一眼就看出来。",
                 "bullets": ["多宠同食时按面孔分别记录进食量", "在 App 里给偏胖的那只减量", "深青绿哑光机身，放进客厅不突兀"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-01"), ("适用宠物", "猫 / 小型犬"), ("适用家庭", "单宠 / 多宠"),
                      ("可选容量", "3L / 6L"), ("无线连接", "Wi-Fi 2.4GHz"), ("产品尺寸", "24.5×20×26.5cm"), ("净重", "1.6kg")],
            "box": ["主机 ×1", "304 不锈钢食盆 ×1", "粮仓盖密封圈 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "会卡粮吗？", "a": "螺旋低速出粮配合红外感应，粮仓快空或出粮异常会在 App 推送提醒。"},
                {"q": "家里两只猫，能分清谁吃得多吗？", "a": "可以。AI 逐餐识别每只宠物的脸，App 里分别显示每只的进食克数和周报。"},
                {"q": "粮仓怎么清洗？", "a": "一键拆下粮仓与食盆，清水冲洗即可，也支持放入洗碗机。"},
            ],
            "scene_tags": ["多宠家庭", "出差/加班", "体重管理", "客厅摆放"],
            "alts": {"scene": "客厅里橘猫和小型犬同时围着 PurrFeeder 标准款进食", "detail": "标准款镜头、出粮口与密封盖特写"},
        },
        "en": {
            "eyebrow": "Flagship standard · AI multi-pet recognition",
            "tagline": "A multi-pet home finally knows who eats how much",
            "summary": "One feeder keeps track of every bowl: AI recognizes each pet's face meal by meal and logs how much they ate, while the 5 L double-sealed bin, quiet motor and anti-jam auger make trips and late nights worry-free.",
            "stats": [("5L+", "Double-sealed food bin"), ("Wi-Fi 2.4G", "Remote management"), ("<35dB", "Quiet dispensing")],
            "highlights": [
                {"icon": "ai", "title": "AI recognizes each pet", "desc": "Identifies faces meal by meal and logs grams eaten for each pet."},
                {"icon": "clock", "title": "Timed, portioned meals", "desc": "Set a plan by weight and meal count; food drops right on time."},
                {"icon": "seal", "title": "5 L double-sealed bin", "desc": "A two-layer seal locks in freshness—kibble stays crisp for a month."},
                {"icon": "clean", "title": "One-press teardown", "desc": "Lift off the bin and stainless bowl to rinse, or run them in the dishwasher."},
            ],
            "showcase": [
                {"img": "images/story/p01-detail.jpg", "tag": "Detail 01", "title": "The dispensing path you can see",
                 "desc": "Camera, outlet and sealed lid work together so every portion lands in the bowl as planned.",
                 "bullets": ["Infrared sensing confirms bowl position; low-food and jam alerts go to the app", "Slow auger keeps kibble whole—no crumbs, no jams", "304 stainless bowl lifts out for rinsing"]},
                {"img": "images/story/p01-scene.jpg", "tag": "Scene 02", "title": "Two little dinner tables in the living room",
                 "desc": "A cat and a small dog can eat side by side—each one's portion is logged, so sneaky extra meals show up right away.",
                 "bullets": ["Each pet is recognized and its intake logged separately", "Trim portions for the heavier pet in the app", "Matte deep-teal body blends into the living room"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-01"), ("For pets", "Cats / small dogs"), ("Household", "Single / multi-pet"),
                      ("Capacities", "3L / 6L"), ("Wireless", "Wi-Fi 2.4GHz"), ("Dimensions", "24.5×20×26.5cm"), ("Net weight", "1.6kg")],
            "box": ["Main unit ×1", "304 stainless bowl ×1", "Bin lid gasket ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Will it jam?", "a": "The slow auger works with infrared sensing, and the app pushes a reminder when the bin is low or feeding is abnormal."},
                {"q": "Can it tell which of my two cats eats more?", "a": "Yes. AI recognizes each cat meal by meal, and the app shows grams eaten and a weekly report for each one."},
                {"q": "How do I clean the bin?", "a": "Lift off the bin and bowl with one press, rinse under the tap, or run them through the dishwasher."},
            ],
            "scene_tags": ["Multi-pet homes", "Trips & overtime", "Weight management", "Living room"],
            "alts": {"scene": "An orange cat and a small dog eating together from the PurrFeeder Standard in a living room", "detail": "Close-up of the Standard camera, dispensing outlet and sealed lid"},
        },
    },

    # ------------------------------------------------------------------ 2 静音款
    2: {
        "zh": {
            "eyebrow": "卧室友好 · 低噪电机",
            "tagline": "半夜出粮，只吵醒猫，不吵醒你",
            "summary": "低噪电机加侧面吸音孔阵列，运行声音压在 35 分贝以下；搭配不锈钢单碗，放在卧室床头也像没开机一样安静。",
            "stats": [("<35dB", "运行噪音"), ("3–5L", "粮仓容量"), ("24h", "定时计划")],
            "highlights": [
                {"icon": "mute", "title": "低于 35 分贝", "desc": "低噪电机配合吸音棉，夜间出粮几乎听不见。"},
                {"icon": "seal", "title": "侧壁吸音孔阵列", "desc": "机身侧面开孔分散振动与噪音，不闷声。"},
                {"icon": "bowl", "title": "不锈钢食盆", "desc": "落粮不粘碗、不挂油，吃完一冲就干净。"},
                {"icon": "clock", "title": "夜宵准点出粮", "desc": "凌晨加餐也按计划执行，浅眠的人不用起身。"},
            ],
            "showcase": [
                {"img": "images/story/p02-detail.jpg", "tag": "细节 01", "title": "安静从侧面开始",
                 "desc": "侧面吸音孔阵列和不锈钢碗，是这台机器安静的两件法宝。",
                 "bullets": ["吸音孔阵列分散电机振动，整机运行更轻", "不锈钢碗落粮声更闷，不会「叮当」响", "出粮口加装软胶挡片，减少颗粒撞击声"]},
                {"img": "images/story/p02-scene.jpg", "tag": "场景 02", "title": "放在卧室也不扰眠",
                 "desc": "银渐层在卧室里安心吃夜宵，主人一觉睡到天亮。",
                 "bullets": ["适合卧室、书房等对声音敏感的摆放位置", "出粮结束后自动进入静音待机", "可用 App 把夜间出粮调成更轻的小份量"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-02"), ("适用宠物", "猫 / 小型犬"), ("适用家庭", "单宠 / 多宠"),
                      ("粮仓容量", "3–5L"), ("运行噪音", "<35dB"), ("机身结构", "侧壁吸音孔阵列"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "不锈钢食盆 ×1", "吸音侧盖 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "35 分贝是什么概念？", "a": "大约相当于图书馆里的轻声耳语，卧室床头使用基本不影响睡眠。"},
                {"q": "出粮时会不会有碗响？", "a": "不锈钢碗配软胶挡片，落粮声已经压低，比普通金属碗轻很多。"},
                {"q": "两只猫都能用吗？", "a": "可以。3–5L 粮仓满足两只猫一到两周的加餐量，计划按餐次自动分配。"},
            ],
            "scene_tags": ["卧室摆放", "浅眠家庭", "夜间加餐", "单宠/双宠"],
            "alts": {"scene": "卧室里银渐层猫低头在 PurrFeeder 静音款前进食", "detail": "静音款侧面吸音孔阵列与不锈钢碗特写"},
        },
        "en": {
            "eyebrow": "Bedroom friendly · Low-noise motor",
            "tagline": "Midnight meals wake the cat, not you",
            "summary": "A low-noise motor and a side vent array with sound-absorbing lining keep operation under 35 dB; paired with the stainless bowl, it sits on the bedside table as quietly as if it were switched off.",
            "stats": [("<35 dB", "Operating noise"), ("3–5L", "Food bin capacity"), ("24h", "Feeding schedule")],
            "highlights": [
                {"icon": "mute", "title": "Under 35 dB", "desc": "A quiet motor and damping material make night feeding nearly inaudible."},
                {"icon": "seal", "title": "Side acoustic vents", "desc": "Vents on the side spread vibration and noise instead of trapping them."},
                {"icon": "bowl", "title": "Stainless steel bowl", "desc": "Kibble doesn't cling or leave grease; a quick rinse is enough."},
                {"icon": "clock", "title": "On-time midnight snacks", "desc": "Late-night portions still run on schedule—light sleepers stay in bed."},
            ],
            "showcase": [
                {"img": "images/story/p02-detail.jpg", "tag": "Detail 01", "title": "Quiet starts on the side",
                 "desc": "The side acoustic vent array and the stainless bowl are the two secrets behind the hush.",
                 "bullets": ["Acoustic vents spread motor vibration for calmer running", "The steel bowl muffles the drop—no clanging", "A soft flap at the outlet softens each kibble impact"]},
                {"img": "images/story/p02-scene.jpg", "tag": "Scene 02", "title": "Bedroom-proof, sleep-safe",
                 "desc": "A silver shaded cat enjoys a midnight snack while the owner sleeps through till morning.",
                 "bullets": ["Great for bedrooms and studies where sound matters", "Enters silent standby right after dispensing", "Use the app to make night portions smaller and gentler"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-02"), ("For pets", "Cats / small dogs"), ("Household", "Single / multi-pet"),
                      ("Bin capacity", "3–5L"), ("Noise level", "<35 dB"), ("Structure", "Side acoustic vent array"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Stainless bowl ×1", "Acoustic side cover ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "How quiet is 35 dB?", "a": "About the level of a soft whisper in a library—it won't disturb sleep on a bedside table."},
                {"q": "Does the bowl clatter when food drops?", "a": "The stainless bowl and soft flap keep the drop quiet—much softer than a plain metal bowl."},
                {"q": "Can two cats share it?", "a": "Yes. The 3–5 L bin covers one to two weeks of meals for two cats, split by schedule."},
            ],
            "scene_tags": ["Bedroom", "Light sleepers", "Night snacks", "Single or two pets"],
            "alts": {"scene": "A silver shaded cat eating from the PurrFeeder Silent on a bedroom floor", "detail": "Close-up of the Silent's side acoustic vents and stainless bowl"},
        },
    },

    # ------------------------------------------------------------------ 3 猫用款
    3: {
        "zh": {
            "eyebrow": "猫用专属 · 小份量单碗",
            "tagline": "小胃口猫咪的专属小饭桌",
            "summary": "猫耳顶盖配单碗设计，单次最小 5g 小份量出粮，吃多少给多少；防抢食单碗让猫咪低头慢吃，不再把脸埋进粮堆里猛吞。",
            "stats": [("5g", "最小出粮份量"), ("猫耳", "防尘顶盖"), ("单碗", "防抢食设计")],
            "highlights": [
                {"icon": "cat", "title": "猫耳造型顶盖", "desc": "圆润猫耳顶盖防尘防误碰，放客厅也好看。"},
                {"icon": "scale", "title": "5g 小份量", "desc": "小胃口猫咪也能按 5g 递增精确设定。"},
                {"icon": "bowl", "title": "单碗防抢食", "desc": "深口单碗让猫低头慢吃，减少狼吞虎咽。"},
                {"icon": "clock", "title": "少食多餐", "desc": "一天可排多次小份量，贴合猫咪少吃多餐习性。"},
            ],
            "showcase": [
                {"img": "images/story/p03-detail.jpg", "tag": "细节 01", "title": "猫耳顶盖与单碗",
                 "desc": "圆润的猫耳顶盖扣合紧密，单碗碗口深度刚好让猫舒服进食。",
                 "bullets": ["顶盖密封扣合，防尘防猫爪误开", "3L 以下小粮仓，一次加粮新鲜吃完", "单碗可整体取下，清水冲洗无死角"]},
                {"img": "images/story/p03-scene.jpg", "tag": "场景 02", "title": "窗边木桌上的小份早餐",
                 "desc": "橘猫在窗边木桌上慢悠悠吃完一小份，份量刚刚好。",
                 "bullets": ["适合食量小的成年猫和绝育后需要控量的猫", "小份量多次出粮，碗里不剩粮不回潮", "机身小巧，窗台、边几都放得下"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-03"), ("适用宠物", "猫"), ("适用家庭", "单猫"),
                      ("粮仓容量", "3L 以下"), ("最小份量", "5g"), ("碗体配置", "防抢食单碗"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "猫耳防尘顶盖 ×1", "单碗食盆 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "一次最少能出多少？", "a": "最小 5g，可按 5g 递增设置，适合胃口小的猫。"},
                {"q": "猫会把顶盖扒开吗？", "a": "顶盖带密封卡扣，正常猫爪扒不动，取粮需要按压解锁。"},
                {"q": "一天能排几顿？", "a": "建议 3–6 顿小份量，符合猫咪少食多餐的习惯。"},
            ],
            "scene_tags": ["单猫家庭", "小胃口猫咪", "绝育控重", "窗台/边几"],
            "alts": {"scene": "窗边木桌上橘猫低头吃 PurrFeeder 猫用款量出的小份猫粮", "detail": "猫用款猫耳顶盖与单碗特写"},
        },
        "en": {
            "eyebrow": "Made for cats · Small portions, single bowl",
            "tagline": "A little dinner table for cats with little appetites",
            "summary": "Cat-ear lid and single-bowl design with portions as small as 5 g—give exactly what they need. The anti-gorging bowl makes cats eat slowly instead of burying their face in the kibble.",
            "stats": [("5 g", "Smallest portion"), ("Cat-ear", "Dust-proof lid"), ("1 bowl", "Anti-gorging")],
            "highlights": [
                {"icon": "cat", "title": "Cat-ear lid", "desc": "Rounded cat-ear cover keeps dust out and paws off—and looks cute in the living room."},
                {"icon": "scale", "title": "5 g fine portions", "desc": "Cats with small appetites can be fed in precise 5 g steps."},
                {"icon": "bowl", "title": "Single anti-gorging bowl", "desc": "A deeper bowl slows cats down instead of gulping."},
                {"icon": "clock", "title": "Many small meals", "desc": "Schedule several tiny portions a day to match how cats naturally eat."},
            ],
            "showcase": [
                {"img": "images/story/p03-detail.jpg", "tag": "Detail 01", "title": "Cat-ear lid and single bowl",
                 "desc": "The rounded cat-ear lid clicks shut tightly, and the single bowl is just the right depth for comfortable eating.",
                 "bullets": ["Sealed lid keeps dust out and resists curious paws", "Under-3 L bin means every fill is eaten fresh", "The whole bowl lifts off for an easy rinse"]},
                {"img": "images/story/p03-scene.jpg", "tag": "Scene 02", "title": "A small breakfast by the window",
                 "desc": "An orange cat takes its time over a small portion on a wooden side table by the window—just the right size.",
                 "bullets": ["Ideal for light eaters and neutered cats on portion control", "Small frequent meals mean no leftovers going stale", "Compact body fits windowsills and side tables"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-03"), ("For pets", "Cats"), ("Household", "Single cat"),
                      ("Bin capacity", "Under 3L"), ("Smallest portion", "5 g"), ("Bowl", "Anti-gorging single bowl"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Cat-ear dust cover ×1", "Single bowl ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "What is the smallest portion?", "a": "5 g, adjustable in 5 g steps—ideal for cats with small appetites."},
                {"q": "Can my cat pry the lid open?", "a": "The lid has a snap seal; normal paws can't open it—press the latch to unlock for refills."},
                {"q": "How many meals per day?", "a": "We suggest 3–6 small portions a day, which matches a cat's natural grazing habit."},
            ],
            "scene_tags": ["Single-cat homes", "Light eaters", "Neutered cats", "Windowsill or side table"],
            "alts": {"scene": "An orange cat eating a small portion from the PurrFeeder Cat on a wooden window-side table", "detail": "Close-up of the Cat's ear-shaped lid and single bowl"},
        },
    },

    # ------------------------------------------------------------------ 4 犬用款
    4: {
        "zh": {
            "eyebrow": "中大型犬 · 宽口双碗",
            "tagline": "大口吃饭的狗狗，也能吃得斯文",
            "summary": "加大出粮口不怕大颗粒卡粮，宽体双碗一边干粮一边水；出粮速度经过调校，进食再急的中型犬也不会呛着。",
            "stats": [("宽口", "加大出粮口"), ("双碗", "宽体食盆"), ("中型犬", "适用体型")],
            "highlights": [
                {"icon": "bowl", "title": "加大出粮口", "desc": "大颗粒狗粮也能顺畅落下，不卡粮。"},
                {"icon": "drop", "title": "宽体双碗", "desc": "一碗干粮一碗清水，吃粮喝水不用挪窝。"},
                {"icon": "clock", "title": "控速出粮", "desc": "放慢落粮节奏，进食急的狗狗不呛不噎。"},
                {"icon": "shield", "title": "加厚食盆", "desc": "宽底加厚设计，大狗拱来拱去也不翻。"},
            ],
            "showcase": [
                {"img": "images/story/p04-detail.jpg", "tag": "细节 01", "title": "宽口落粮，颗颗顺畅",
                 "desc": "加宽出粮口搭配宽体双碗，大颗粒狗粮也能利落落进碗里。",
                 "bullets": ["出粮口加宽，适配中大颗粒犬粮", "双碗独立卡位，左右互不串味", "食盆宽底防拱，大狗推不翻"]},
                {"img": "images/story/p04-scene.jpg", "tag": "场景 02", "title": "玄关里的拉布拉多食堂",
                 "desc": "拉布拉多在玄关双碗前大口吃饭，不急不呛、刚刚好。",
                 "bullets": ["适合拉布拉多、金毛等中大型犬", "控速落粮，减少狼吞后的打嗝与反刍", "双碗分装，干粮和饮水一次到位"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-04"), ("适用宠物", "中型犬 / 大型犬"), ("适用家庭", "单宠 / 多宠"),
                      ("粮仓容量", "3–5L"), ("出粮口", "加宽口"), ("碗体配置", "宽体双碗"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "宽体双碗食盆 ×1", "加宽出粮口组件 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "大颗粒狗粮会卡吗？", "a": "出粮口已加宽，中大型颗粒狗粮可以顺畅通过。"},
                {"q": "两个碗都是出粮碗吗？", "a": "一个出粮碗、一个饮水碗，吃粮喝水一步到位。"},
                {"q": "狗狗吃太急怎么办？", "a": "控速出粮让每口之间有点间隔，减少呛噎和饭后打嗝。"},
            ],
            "scene_tags": ["中型犬", "进食过快", "单狗家庭", "玄关摆放"],
            "alts": {"scene": "玄关里拉布拉多低头在 PurrFeeder 犬用款双碗前吃狗粮", "detail": "犬用款加宽出粮口与宽体双碗落粮特写"},
        },
        "en": {
            "eyebrow": "Medium & large dogs · Wide-outlet twin bowls",
            "tagline": "Big eaters can still dine politely",
            "summary": "A wider outlet handles large kibble without jamming, and wide twin bowls hold kibble on one side and water on the other. Dispensing speed is tuned so even fast-eating medium dogs don't choke.",
            "stats": [("Wide", "Enlarged outlet"), ("Twin bowls", "Wide-body design"), ("Medium dogs", "Best for")],
            "highlights": [
                {"icon": "bowl", "title": "Enlarged outlet", "desc": "Large dog kibble drops smoothly without jamming."},
                {"icon": "drop", "title": "Wide twin bowls", "desc": "Kibble in one bowl, water in the other—no need to move."},
                {"icon": "clock", "title": "Paced dispensing", "desc": "Slower drops keep fast eaters from gulping or choking."},
                {"icon": "shield", "title": "Reinforced bowls", "desc": "Wide, weighted bases stay put even for enthusiastic dogs."},
            ],
            "showcase": [
                {"img": "images/story/p04-detail.jpg", "tag": "Detail 01", "title": "Wide outlet, smooth drops",
                 "desc": "The widened outlet and wide-body twin bowls let large kibble tumble neatly into place.",
                 "bullets": ["Widened chute fits medium and large kibble", "Each bowl seats separately—no flavors mixing", "Wide base resists nudging and tipping"]},
                {"img": "images/story/p04-scene.jpg", "tag": "Scene 02", "title": "The Lab's kitchen corner",
                 "desc": "A Labrador eats heartily from the twin bowls in the entryway—fast, but never gulping.",
                 "bullets": ["Suits Labradors, Golden Retrievers and other medium-large dogs", "Paced drops reduce gulping, hiccups and regurgitation", "Kibble and water handled in one station"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-04"), ("For pets", "Medium / large dogs"), ("Household", "Single / multi-pet"),
                      ("Bin capacity", "3–5L"), ("Outlet", "Widened chute"), ("Bowls", "Wide twin bowls"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Wide twin-bowl tray ×1", "Widened outlet module ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Will large kibble jam?", "a": "The outlet is widened, so medium and large kibble passes through smoothly."},
                {"q": "Do both bowls dispense food?", "a": "One bowl is for kibble and one for water, so meals and drinks are covered in one spot."},
                {"q": "My dog eats too fast—what can I do?", "a": "Paced dispensing leaves a small gap between bites, reducing choking and post-meal hiccups."},
            ],
            "scene_tags": ["Medium dogs", "Fast eaters", "Single-dog homes", "Entryway"],
            "alts": {"scene": "A Labrador eating from the twin bowls of the PurrFeeder Dog in an entryway", "detail": "Close-up of the Dog's widened outlet dropping kibble into wide twin bowls"},
        },
    },

    # ------------------------------------------------------------------ 5 大容量款
    5: {
        "zh": {
            "eyebrow": "加高粮仓 · 多宠长续航",
            "tagline": "加一次粮，出门一周也不慌",
            "summary": "加高粮仓装得更多，装满够多宠家庭吃上一周多；高柜式结构重心稳，多只猫狗轮着吃也不容易被拱倒。",
            "stats": [("5L+", "加高粮仓"), ("7天+", "多宠续航"), ("加高", "柜式机身")],
            "highlights": [
                {"icon": "layers", "title": "加高粮仓", "desc": "更高的仓体一次装更多，减少频繁补粮。"},
                {"icon": "clock", "title": "多宠长续航", "desc": "五只猫家庭装满能吃一周以上。"},
                {"icon": "seal", "title": "顶盖双重密封", "desc": "大口径顶盖加密封圈，补粮方便又防潮。"},
                {"icon": "shield", "title": "加宽底座", "desc": "柜式机身配加宽底座，多宠同时吃也稳。"},
            ],
            "showcase": [
                {"img": "images/story/p05-detail.jpg", "tag": "细节 01", "title": "加高粮仓与密封盖",
                 "desc": "加高仓体配大口径密封顶盖，一次装满、开盖补粮都省事。",
                 "bullets": ["加高仓体容量更大，减少补粮次数", "大口径顶盖，倒粮不撒漏", "密封圈可拆下清洗，防止陈粮串味"]},
                {"img": "images/story/p05-scene.jpg", "tag": "场景 02", "title": "五口之家的客厅饭点",
                 "desc": "两只猫加一只柯基围着大容量款吃饭，一次加满管一周。",
                 "bullets": ["多宠同时进食也能按计划分批出粮", "装满一次约满足两只猫加一只小型犬十天", "放在客厅角落，机身稳当不占地"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-05"), ("适用宠物", "猫 / 中小型犬"), ("适用家庭", "多宠家庭"),
                      ("粮仓容量", "5L 以上（加高仓）"), ("建议喂食", "多宠 7–10 天"), ("机身结构", "柜式加高机身"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "加高粮仓组件 ×1", "食盆 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "装满能吃多久？", "a": "按两只猫加一只小型犬的食量，装满一次大约可以吃十天。"},
                {"q": "粮放久了会受潮吗？", "a": "顶盖有双重密封圈，正常使用两周内粮都保持酥脆。"},
                {"q": "加高机身会不会容易倒？", "a": "底座已加宽，重心靠下，多宠同时进食也不容易被拱倒。"},
            ],
            "scene_tags": ["多宠家庭", "出差旅行", "长期外出", "客厅角落"],
            "alts": {"scene": "客厅里两只猫和一只柯基围着 PurrFeeder 大容量款进食", "detail": "大容量款加高粮仓与密封盖特写"},
        },
        "en": {
            "eyebrow": "Tall bin · Long-range multi-pet feeding",
            "tagline": "Fill it once and leave for a week without worry",
            "summary": "The taller bin holds more—one fill keeps a multi-pet household fed for over a week. The tower-style body has a low center of gravity, so it stays upright even when several pets crowd around.",
            "stats": [("5L+", "Tall food bin"), ("7+ days", "Multi-pet supply"), ("Tall", "Tower body")],
            "highlights": [
                {"icon": "layers", "title": "Taller food bin", "desc": "A taller chamber takes more kibble and cuts down on refills."},
                {"icon": "clock", "title": "Week-long supply", "desc": "A five-cat household gets more than a week from one fill."},
                {"icon": "seal", "title": "Double-sealed lid", "desc": "A wide-mouth lid with sealing ring keeps kibble fresh and refills easy."},
                {"icon": "shield", "title": "Widened base", "desc": "Tower body on a broad base stays steady when several pets eat at once."},
            ],
            "showcase": [
                {"img": "images/story/p05-detail.jpg", "tag": "Detail 01", "title": "Tall bin and sealed lid",
                 "desc": "A tall chamber with a wide-mouth sealed lid—one full fill, easy top-ups.",
                 "bullets": ["Taller chamber means fewer refills", "Wide-mouth lid is easy to pour into without spills", "Removable gasket washes clean so old flavors don't linger"]},
                {"img": "images/story/p05-scene.jpg", "tag": "Scene 02", "title": "Dinner time for a five-pet family",
                 "desc": "Two cats and a corgi gather around the Large—one fill lasts a week plus.",
                 "bullets": ["Scheduled batches keep multi-pet meals organized", "A full load lasts about ten days for two cats and a small dog", "Tucks into a living-room corner without taking space"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-05"), ("For pets", "Cats / small & medium dogs"), ("Household", "Multi-pet homes"),
                      ("Bin capacity", "Over 5L (tall bin)"), ("Feeding span", "7–10 days for multiple pets"), ("Body", "Tall tower body"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Tall bin module ×1", "Food bowl ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "How long does one fill last?", "a": "For two cats and a small dog, a full fill lasts roughly ten days."},
                {"q": "Will kibble go stale over time?", "a": "The lid has a double sealing ring—kibble stays crisp for about two weeks in normal use."},
                {"q": "Is the tall body easy to tip?", "a": "The base is widened and the weight sits low, so it stays put even with several pets eating together."},
            ],
            "scene_tags": ["Multi-pet homes", "Business trips", "Long absences", "Living-room corner"],
            "alts": {"scene": "Two cats and a corgi eating around the PurrFeeder Large in a living room", "detail": "Close-up of the Large's tall food bin and sealed lid"},
        },
    },

    # ------------------------------------------------------------------ 6 迷你款
    6: {
        "zh": {
            "eyebrow": "小户型友好 · 紧凑机身",
            "tagline": "巴掌大的台面，也放得下它的饭堂",
            "summary": "紧凑机身只占一个咖啡杯的位置，小户型厨房台面、玄关柜都能放；小份量定时出粮，单只猫或小型犬的三餐都安排得明明白白。",
            "stats": [("迷你", "机身尺寸"), ("3L 以下", "粮仓容量"), ("猫/小型犬", "适用宠物")],
            "highlights": [
                {"icon": "box", "title": "紧凑小机身", "desc": "宽度接近一个马克杯，窄台面也能稳稳放下。"},
                {"icon": "clock", "title": "三餐定时", "desc": "早晚加一顿小份量，加班晚归也不怕饿着。"},
                {"icon": "clean", "title": "小粮仓好清洗", "desc": "小容量一次吃完，拆洗也更快。"},
                {"icon": "shield", "title": "防滑底座", "desc": "底部防滑垫，机器轻但不乱跑。"},
            ],
            "showcase": [
                {"img": "images/story/p06-detail.jpg", "tag": "细节 01", "title": "俯拍小巧机身",
                 "desc": "俯看过去只有一个咖啡杯大小，出粮口与食盆紧凑集成。",
                 "bullets": ["机身窄，厨房台面、书架隔层都放得下", "透明视窗随时看见余粮", "底部防滑垫，机器不轻易滑动"]},
                {"img": "images/story/p06-scene.jpg", "tag": "场景 02", "title": "小厨房台面上的迷你饭堂",
                 "desc": "咖啡杯旁放着迷你款，小猫凑过来刚好够得着。",
                 "bullets": ["适合单身公寓、出租屋等小空间", "单只猫或小型犬的早晚两顿足够", "奶白与深青配色，跟台面家电很搭"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-06"), ("适用宠物", "猫 / 小型犬"), ("适用家庭", "单宠"),
                      ("粮仓容量", "3L 以下"), ("机身特点", "紧凑迷你机身"), ("摆放建议", "厨房台面 / 玄关柜"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "小号食盆 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "容量会不会太小？", "a": "不到 3L 的粮仓对单只猫大约能吃一到两周，刚好保证粮新鲜。"},
                {"q": "适合小型犬吗？", "a": "适合比熊、吉娃娃等小型犬，使用小颗粒或常规颗粒犬粮都可以。"},
                {"q": "占多大地方？", "a": "机身宽度接近一个马克杯，放在厨房台面或玄关柜上都绰绰有余。"},
            ],
            "scene_tags": ["小户型", "出租屋", "单猫家庭", "小型犬"],
            "alts": {"scene": "小厨房台面上咖啡杯旁的 PurrFeeder 迷你款与一只小猫", "detail": "迷你款俯拍：小巧机身与出粮口特写"},
        },
        "en": {
            "eyebrow": "Apartment friendly · Compact body",
            "tagline": "Fits on a countertop the size of a coaster",
            "summary": "The compact body takes up about as much room as a coffee mug, fitting small kitchen counters and entryway cabinets alike. Timed small portions keep a single cat or small dog on a clear three-meal routine.",
            "stats": [("Mini", "Body size"), ("Under 3L", "Bin capacity"), ("Cats / small dogs", "For pets")],
            "highlights": [
                {"icon": "box", "title": "Compact body", "desc": "About as wide as a mug—sits securely on narrow counters."},
                {"icon": "clock", "title": "Scheduled meals", "desc": "Breakfast, dinner and a small extra—no hungry nights when you're late."},
                {"icon": "clean", "title": "Easy-to-wash small bin", "desc": "The small bin empties quickly and washes in a flash."},
                {"icon": "shield", "title": "Non-slip base", "desc": "Anti-slip pads keep the light body exactly where you put it."},
            ],
            "showcase": [
                {"img": "images/story/p06-detail.jpg", "tag": "Detail 01", "title": "Small from above",
                 "desc": "From overhead it's barely bigger than a coffee mug—outlet and bowl packed into one tight footprint.",
                 "bullets": ["Narrow body fits counters and shelf cubbies", "Clear window shows the remaining kibble at a glance", "Anti-slip base keeps it from sliding"]},
                {"img": "images/story/p06-scene.jpg", "tag": "Scene 02", "title": "A mini canteen on a small kitchen counter",
                 "desc": "The Mini sits beside a coffee cup, right where a kitten can reach.",
                 "bullets": ["Made for studios and rentals", "Enough for breakfast and dinner for one cat or small dog", "Cream and teal tones match countertop appliances"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-06"), ("For pets", "Cats / small dogs"), ("Household", "Single pet"),
                      ("Bin capacity", "Under 3L"), ("Body", "Compact mini body"), ("Placement", "Kitchen counter / entryway cabinet"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Small bowl ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Is the bin too small?", "a": "Under 3 L lasts about one to two weeks for a single cat, which keeps kibble fresh."},
                {"q": "Is it suitable for small dogs?", "a": "Yes—Bichons, Chihuahuas and other small breeds do fine with small or regular kibble."},
                {"q": "How much space does it take?", "a": "The body is about as wide as a mug—easy to place on a kitchen counter or entryway cabinet."},
            ],
            "scene_tags": ["Small apartments", "Rentals", "Single-cat homes", "Small dogs"],
            "alts": {"scene": "A kitten beside the PurrFeeder Mini and a coffee cup on a small kitchen counter", "detail": "Top-down view of the Mini's compact body and outlet"},
        },
    },

    # ------------------------------------------------------------------ 7 Pro 款
    7: {
        "zh": {
            "eyebrow": "旗舰 Pro · 双碗分餐",
            "tagline": "多只宠物，各吃各的那一碗",
            "summary": "Pro 款用双碗分餐把多宠喂食拆开管：大容量粮仓配暖砂色双碗，左右两碗可按计划分餐，App 里每只宠物的进食记录清清楚楚。",
            "stats": [("双碗", "独立分餐"), ("5L+", "大容量粮仓"), ("多宠", "分餐管理")],
            "highlights": [
                {"icon": "bowl", "title": "双碗分餐", "desc": "左右两碗独立出粮，多只宠物分开吃。"},
                {"icon": "layers", "title": "大容量粮仓", "desc": "一次加满管一整天，多宠家庭更省心。"},
                {"icon": "ai", "title": "进食记录", "desc": "App 里看清每只宠物吃了多少、什么时候吃。"},
                {"icon": "scale", "title": "按只定量", "desc": "每只宠物单独设定份量与餐次。"},
            ],
            "showcase": [
                {"img": "images/story/p07-detail.jpg", "tag": "细节 01", "title": "双碗分餐与暖砂色机身",
                 "desc": "暖砂色双碗并排卡位，分餐机构把两份粮分别送进左右碗。",
                 "bullets": ["左右碗可按份量分别设定", "大粮仓顶部开盖，一次补满更省事", "双碗可整体拆下清洗"]},
                {"img": "images/story/p07-scene.jpg", "tag": "场景 02", "title": "两猫一狗的分餐时间",
                 "desc": "两只猫和一只柯基围着 Pro 双碗分餐，各吃各的不打架。",
                 "bullets": ["适合三只及以上猫狗共处的家庭", "两只猫加一只柯基，一周只需补一次粮", "暖砂色机身更衬原木地板"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-07"), ("适用宠物", "猫 / 犬"), ("适用家庭", "多宠家庭"),
                      ("粮仓容量", "5L 以上"), ("碗体配置", "暖砂色双碗分餐"), ("分餐方式", "左右独立落粮"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "暖砂色双碗食盆 ×1", "分餐出粮组件 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "两个碗能出不同份量吗？", "a": "可以。左右碗分别设置份量，挑食或少吃的那只不会被多喂。"},
                {"q": "三只宠物怎么分两个碗？", "a": "按进食习惯把两只分配在同一时段或错开餐次，计划里可以分别设定时间。"},
                {"q": "粮仓多大？", "a": "5L 以上大粮仓，两只猫加一只柯基大约一周补一次粮。"},
            ],
            "scene_tags": ["多宠家庭", "分餐喂养", "两猫一狗", "原木家居"],
            "alts": {"scene": "客厅里两只猫和一只柯基在 PurrFeeder Pro 双碗前分餐", "detail": "Pro 款暖砂色双碗分餐与大粮仓特写"},
        },
        "en": {
            "eyebrow": "Flagship Pro · Twin-bowl split feeding",
            "tagline": "Several pets, each with their own bowl",
            "summary": "The Pro splits multi-pet feeding into separate lanes: a large bin feeds warm-sand twin bowls, each bowl dispenses on its own schedule, and the app keeps a clear intake log for every pet.",
            "stats": [("Twin bowls", "Independent portions"), ("5L+", "Large food bin"), ("Multi-pet", "Split feeding")],
            "highlights": [
                {"icon": "bowl", "title": "Twin-bowl split feeding", "desc": "Left and right bowls dispense independently so pets eat apart."},
                {"icon": "layers", "title": "Large food bin", "desc": "One refill covers a full day—less hassle for multi-pet homes."},
                {"icon": "ai", "title": "Intake logging", "desc": "See in the app how much each pet ate and when."},
                {"icon": "scale", "title": "Portions per pet", "desc": "Set portion size and meal times for each pet separately."},
            ],
            "showcase": [
                {"img": "images/story/p07-detail.jpg", "tag": "Detail 01", "title": "Twin bowls and a warm-sand body",
                 "desc": "The warm-sand twin bowls click in side by side, and the split mechanism sends each portion to its own bowl.",
                 "bullets": ["Left and right bowls take separate portion settings", "Wide top lid makes refilling a one-scoop job", "Both bowls lift out together for washing"]},
                {"img": "images/story/p07-scene.jpg", "tag": "Scene 02", "title": "Dinner for two cats and a corgi",
                 "desc": "Two cats and a corgi share the Pro's twin bowls—everyone eats their own share, no squabbles.",
                 "bullets": ["Made for households with three or more pets", "Two cats plus a corgi need only one refill a week", "Warm-sand finish pairs nicely with wood floors"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-07"), ("For pets", "Cats / dogs"), ("Household", "Multi-pet homes"),
                      ("Bin capacity", "Over 5L"), ("Bowls", "Warm-sand twin bowls"), ("Split feeding", "Independent left/right drops"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Warm-sand twin bowl tray ×1", "Split-feeding outlet module ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Can the two bowls give different amounts?", "a": "Yes. Set each bowl separately so a picky or light eater isn't overfed."},
                {"q": "How do three pets share two bowls?", "a": "Pair pets by habit or stagger meal times—each schedule can be set independently."},
                {"q": "How big is the bin?", "a": "Over 5 L; two cats plus a corgi need about one refill a week."},
            ],
            "scene_tags": ["Multi-pet homes", "Split feeding", "Two cats and a dog", "Wood-toned interiors"],
            "alts": {"scene": "Two cats and a corgi eating from the PurrFeeder Pro's twin bowls in a living room", "detail": "Close-up of the Pro's warm-sand twin bowls and large bin"},
        },
    },

    # ------------------------------------------------------------------ 8 双碗款
    8: {
        "zh": {
            "eyebrow": "双不锈钢碗 · 防抢食",
            "tagline": "两只狗狗，一碗一个，谁也别抢",
            "summary": "不锈钢双碗同时出粮，落粮量左右均匀；两只狗并排各吃各的，再也不用守在旁边拉架，两个碗还都能拆下来冲洗。",
            "stats": [("双碗", "不锈钢食盆"), ("均匀", "左右同步落粮"), ("5L+", "粮仓容量")],
            "highlights": [
                {"icon": "bowl", "title": "304 不锈钢双碗", "desc": "两只狗同时开饭，防抢食不护食。"},
                {"icon": "scale", "title": "左右均匀落粮", "desc": "两碗同步出粮，差不多同时吃完。"},
                {"icon": "clean", "title": "双碗可拆洗", "desc": "每个碗独立取下，冲洗方便不串味。"},
                {"icon": "clock", "title": "双犬定时计划", "desc": "早晚两顿按时出粮，主人出门也放心。"},
            ],
            "showcase": [
                {"img": "images/story/p08-detail.jpg", "tag": "细节 01", "title": "双碗均匀落粮",
                 "desc": "两个不锈钢碗同时接粮，分量一致，谁也不会多吃一口。",
                 "bullets": ["双碗落粮量左右均衡", "304 不锈钢内壁，不挂油、不存味", "碗沿圆润，狗狗舔食不硌嘴"]},
                {"img": "images/story/p08-scene.jpg", "tag": "场景 02", "title": "两只金毛的和平晚餐",
                 "desc": "两只金毛并排站在双碗前吃饭，各吃各的，不再打架。",
                 "bullets": ["适合两只中大型犬同时进食", "彻底告别一个碗抢来抢去的场面", "加宽双碗间距，大狗并排不碰头"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-08"), ("适用宠物", "犬"), ("适用家庭", "多宠"),
                      ("粮仓容量", "5L 以上"), ("碗体材质", "304 不锈钢双碗"), ("落粮方式", "双碗同步均匀出粮"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "304 不锈钢双碗 ×1", "双碗托盘 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "两个碗出粮一样多吗？", "a": "同步均匀落粮，两碗的量基本一致，也可以按需微调。"},
                {"q": "两只狗会不会还是抢？", "a": "双碗之间留有间距，两只狗并排吃各自的那碗，抢食明显减少。"},
                {"q": "碗能放洗碗机吗？", "a": "不锈钢双碗可以放进洗碗机，也可以直接手洗。"},
            ],
            "scene_tags": ["双犬家庭", "防抢食", "中大型犬", "和事佬必备"],
            "alts": {"scene": "两只金毛并排站在 PurrFeeder 双碗款前同时吃狗粮", "detail": "双碗款两只不锈钢碗均匀落粮特写"},
        },
        "en": {
            "eyebrow": "Stainless twin bowls · No more food guarding",
            "tagline": "Two dogs, two bowls—nobody has to guard dinner",
            "summary": "Stainless twin bowls dispense at the same time and at the same rate, so two dogs eat side by side instead of fighting over one bowl. You no longer have to referee dinner, and both bowls lift off for rinsing.",
            "stats": [("Twin", "Stainless bowls"), ("Even", "Synchronized drops"), ("5L+", "Bin capacity")],
            "highlights": [
                {"icon": "bowl", "title": "304 stainless twin bowls", "desc": "Two dogs start dinner at once—less guarding, less stealing."},
                {"icon": "scale", "title": "Even left and right drops", "desc": "Both bowls fill in sync, so they finish at about the same time."},
                {"icon": "clean", "title": "Both bowls removable", "desc": "Each bowl lifts off separately for easy washing without lingering smells."},
                {"icon": "clock", "title": "Two-dog schedule", "desc": "Breakfast and dinner dispensed on time, even when you're out."},
            ],
            "showcase": [
                {"img": "images/story/p08-detail.jpg", "tag": "Detail 01", "title": "Even drops into both bowls",
                 "desc": "Both stainless bowls catch kibble at once, in matching portions—no one gets an extra bite.",
                 "bullets": ["Balanced dispensing across left and right bowls", "304 stainless interior resists grease and odors", "Rounded rims are gentle on tongues"]},
                {"img": "images/story/p08-scene.jpg", "tag": "Scene 02", "title": "A peaceful dinner for two Goldens",
                 "desc": "Two Golden Retrievers stand side by side at the twin bowls, each with their own—no more scuffles.",
                 "bullets": ["Suits two medium or large dogs eating together", "Goodbye to tug-of-war over a single bowl", "Wider bowl spacing means big heads don't collide"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-08"), ("For pets", "Dogs"), ("Household", "Multi-pet"),
                      ("Bin capacity", "Over 5L"), ("Bowls", "304 stainless twin bowls"), ("Dispensing", "Synchronized even drops"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "304 stainless twin bowls ×1", "Twin bowl tray ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Do both bowls get the same amount?", "a": "Dispensing is synchronized and even, so the portions match—you can fine-tune if needed."},
                {"q": "Will the two dogs still fight?", "a": "The bowls are spaced apart so each dog eats from its own—food guarding drops noticeably."},
                {"q": "Are the bowls dishwasher safe?", "a": "Yes, the stainless twin bowls can go in the dishwasher or be hand-washed."},
            ],
            "scene_tags": ["Two-dog homes", "Anti-guarding", "Medium & large dogs", "Peace at mealtime"],
            "alts": {"scene": "Two Golden Retrievers eating side by side from the PurrFeeder Twin Bowl", "detail": "Close-up of kibble dropping evenly into both stainless bowls"},
        },
    },
# ------------------------------------------------------------------ 9 轻量款
    9: {
        "zh": {
            "eyebrow": "轻巧机身 · 随行便携",
            "tagline": "拎起来就走，搬到哪都开饭",
            "summary": "整机比普通款轻了一大截，单手就能拎起粮仓去洗；周末带猫回爸妈家、搬家、旅行，塞进后备箱插上电就能安静出粮。",
            "stats": [("轻量", "整机减重"), ("3–5L", "粮仓容量"), ("便携", "后备箱友好")],
            "highlights": [
                {"icon": "feather", "title": "整机轻巧", "desc": "单手就能拎起粮仓，搬家旅行都方便。"},
                {"icon": "mute", "title": "静音出粮", "desc": "到了新地方插电就用，出粮声不吵人。"},
                {"icon": "box", "title": "紧凑好收纳", "desc": "机身细长，塞进后备箱和行李箱侧袋都行。"},
                {"icon": "clock", "title": "按计划开饭", "desc": "换个地方也能延续原来的喂食计划。"},
            ],
            "showcase": [
                {"img": "images/story/p09-detail.jpg", "tag": "细节 01", "title": "纤细机身侧面",
                 "desc": "从侧面看又薄又直，重量集中在底部，拎着不晃。",
                 "bullets": ["机身纤细，占地小，方便随身携带", "粮仓一提就起，单手可拆洗", "底部配重让出粮时稳稳站住"]},
                {"img": "images/story/p09-scene.jpg", "tag": "场景 02", "title": "后备箱旁的出行饭点",
                 "desc": "周末出行，行李箱旁放着轻量款，猫在阳台边照常开饭。",
                 "bullets": ["适合经常搬家、两地跑的养宠家庭", "到新环境插电即用，不用重新折腾设置", "出粮安静，陌生环境也不吓到猫"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-09"), ("适用宠物", "猫"), ("适用家庭", "单宠"),
                      ("粮仓容量", "3–5L"), ("机身特点", "轻量便携机身"), ("运行噪音", "静音出粮"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "食盆 ×1", "电源适配器 ×1", "便携收纳袋 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "能带出门用吗？", "a": "可以。机身轻巧，塞进后备箱没问题，到目的地插电就能用。"},
                {"q": "换了地方要重新设置吗？", "a": "不用。联网后原来的喂食计划会自动同步，按点出粮。"},
                {"q": "洗粮仓费劲吗？", "a": "粮仓一提就起，单手也能拆下冲洗，不费劲。"},
            ],
            "scene_tags": ["经常搬家", "周末出行", "单猫家庭", "小空间"],
            "alts": {"scene": "阳台行李箱旁放着 PurrFeeder 轻量款，一只猫在旁进食", "detail": "轻量款纤细机身侧面特写"},
        },
        "en": {
            "eyebrow": "Lightweight body · Made to travel",
            "tagline": "Pick it up and go—dinner is served anywhere",
            "summary": "Noticeably lighter than the standard model, the bin lifts off with one hand for washing. Weekend trips to the parents, moving day or a road trip: slip it into the trunk, plug it in and it dispenses quietly.",
            "stats": [("Light", "Reduced weight"), ("3–5L", "Bin capacity"), ("Portable", "Trunk-friendly")],
            "highlights": [
                {"icon": "feather", "title": "Lightweight body", "desc": "Lift the bin one-handed—easy to move or pack."},
                {"icon": "mute", "title": "Quiet dispensing", "desc": "Plug in at a new place and it serves calmly."},
                {"icon": "box", "title": "Easy to stow", "desc": "Slim body fits a trunk or a suitcase side pocket."},
                {"icon": "clock", "title": "Same feeding plan", "desc": "Keep the usual schedule wherever you go."},
            ],
            "showcase": [
                {"img": "images/story/p09-detail.jpg", "tag": "Detail 01", "title": "Slim side profile",
                 "desc": "Thin and straight from the side, with weight kept low so it carries without wobbling.",
                 "bullets": ["Slim footprint is easy to carry along", "Bin lifts off with one hand for washing", "Low-set weight keeps it steady while dispensing"]},
                {"img": "images/story/p09-scene.jpg", "tag": "Scene 02", "title": "Mealtime by the suitcase",
                 "desc": "Weekend away: the Light sits beside the suitcase on the balcony while the cat eats as usual.",
                 "bullets": ["Ideal for owners who move or travel often", "Plug-and-play in a new place—no need to redo settings", "Quiet drops won't startle cats in unfamiliar rooms"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-09"), ("For pets", "Cats"), ("Household", "Single pet"),
                      ("Bin capacity", "3–5L"), ("Body", "Lightweight portable body"), ("Noise", "Quiet dispensing"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Food bowl ×1", "Power adapter ×1", "Carry pouch ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Can I take it traveling?", "a": "Yes—the body is light enough for a car trunk, and it works as soon as you plug it in."},
                {"q": "Do I need to set it up again in a new place?", "a": "No. Once online, your feeding plan syncs back automatically."},
                {"q": "Is the bin hard to wash?", "a": "The bin lifts off with one hand and rinses quickly—no hassle."},
            ],
            "scene_tags": ["Frequent movers", "Weekend trips", "Single-cat homes", "Small spaces"],
            "alts": {"scene": "The PurrFeeder Light beside a suitcase on a balcony with a cat eating nearby", "detail": "Close-up of the Light's slim side body"},
        },
    },

    # ------------------------------------------------------------------ 10 尊享款
    10: {
        "zh": {
            "eyebrow": "旗舰尊享 · 称重记录 + 远程补喂",
            "tagline": "每一克都称得清，半夜加餐点一下就送",
            "summary": "称重底座记录每餐吃进去的克数，多重密封圈把粮锁在大理石橱柜般的干爽里；加班晚归在 App 点一下远程补喂，给猫加顿夜宵。",
            "stats": [("称重", "每餐记录"), ("远程补喂", "App 一键加餐"), ("多重密封", "防潮锁鲜")],
            "highlights": [
                {"icon": "weight", "title": "称重记录", "desc": "底座逐餐称重，吃了几克 App 里看得见。"},
                {"icon": "ai", "title": "远程补喂", "desc": "出门在外点一下，额外加一餐小份量。"},
                {"icon": "seal", "title": "多层密封圈", "desc": "仓盖、仓口、出粮口多重密封，潮气进不来。"},
                {"icon": "shield", "title": "旗舰配置", "desc": "5L+ 大粮仓与扎实做工，一台用很多年。"},
            ],
            "showcase": [
                {"img": "images/story/p10-detail.jpg", "tag": "细节 01", "title": "多层密封圈与称重底座",
                 "desc": "仓盖与仓口的多层密封圈层层咬合，称重底座把每餐分量称得明明白白。",
                 "bullets": ["仓盖、仓口、出粮口三重密封", "高精度称重底座，记录每餐进食克数", "密封圈可拆下清洗，长期使用不发黏"]},
                {"img": "images/story/p10-scene.jpg", "tag": "场景 02", "title": "高级公寓里的布偶猫",
                 "desc": "布偶猫在大理石地板上慢慢吃，主人在公司远程加餐。",
                 "bullets": ["适合对粮的新鲜度要求高的家庭", "App 远程补喂，临时加班也不怕猫饿着", "称重曲线看出猫的食欲变化"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-10"), ("适用宠物", "猫 / 犬"), ("适用家庭", "单宠 / 多宠"),
                      ("粮仓容量", "5L 以上"), ("核心配置", "称重底座 + 远程补喂"), ("密封结构", "多层密封圈"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "称重底座 ×1", "不锈钢食盆 ×1", "密封圈备用件 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "称重有多准？", "a": "底座会把每餐的进食克数记录到 App，方便你观察食欲变化。"},
                {"q": "远程补喂怎么用？", "a": "在 App 里点「远程补喂」选择份量，机器会立即按份出粮。"},
                {"q": "密封真的能防潮吗？", "a": "仓盖、仓口与出粮口三重密封，靠海或梅雨季也能保持酥脆。"},
            ],
            "scene_tags": ["精品养宠", "食欲监测", "加班族", "高级公寓"],
            "alts": {"scene": "大理石地板上的布偶猫在 PurrFeeder 尊享款前进食", "detail": "尊享款多层密封圈与称重底座特写"},
        },
        "en": {
            "eyebrow": "Flagship Premium · Weigh-in logging + remote top-up",
            "tagline": "Every gram logged, and a midnight snack one tap away",
            "summary": "The weighing base records grams eaten at every meal, while multi-layer seals keep kibble as dry as a marble pantry. When work runs late, tap once in the app for a remote top-up and give your cat a late-night bite.",
            "stats": [("Weigh-in", "Per-meal logging"), ("Remote top-up", "One-tap extra meal"), ("Multi-seal", "Freshness lock")],
            "highlights": [
                {"icon": "weight", "title": "Weigh-in logging", "desc": "The base weighs each meal so the app shows exactly how many grams were eaten."},
                {"icon": "ai", "title": "Remote top-up", "desc": "Away from home, tap once for an extra small portion."},
                {"icon": "seal", "title": "Multi-layer seals", "desc": "Lid, rim and outlet are all sealed—no moisture gets in."},
                {"icon": "shield", "title": "Flagship build", "desc": "A 5L+ bin and solid construction meant to last years."},
            ],
            "showcase": [
                {"img": "images/story/p10-detail.jpg", "tag": "Detail 01", "title": "Multi-layer seals and weighing base",
                 "desc": "Sealing rings lock at the lid and rim, and the weighing base accounts for every portion.",
                 "bullets": ["Triple sealing at lid, rim and outlet", "High-precision base logs grams eaten per meal", "Seals lift out to clean and won't get tacky over time"]},
                {"img": "images/story/p10-scene.jpg", "tag": "Scene 02", "title": "A Ragdoll in a city apartment",
                 "desc": "The Ragdoll dines slowly on the marble floor while its owner sends a remote top-up from the office.",
                 "bullets": ["Great for homes that care about kibble freshness", "Remote top-up covers surprise late nights", "Weight curves show changes in appetite"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-10"), ("For pets", "Cats / dogs"), ("Household", "Single / multi-pet"),
                      ("Bin capacity", "Over 5L"), ("Key features", "Weighing base + remote top-up"), ("Sealing", "Multi-layer rings"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Weighing base ×1", "Stainless bowl ×1", "Spare sealing ring ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "How accurate is the weighing?", "a": "The base logs grams eaten per meal to the app so you can follow appetite changes."},
                {"q": "How does remote top-up work?", "a": "In the app, tap Remote top-up and choose a portion size—the feeder dispenses it right away."},
                {"q": "Do the seals really block moisture?", "a": "Triple seals at lid, rim and outlet keep kibble crisp even near the coast or during rainy season."},
            ],
            "scene_tags": ["Premium pet care", "Appetite tracking", "Late workers", "City apartments"],
            "alts": {"scene": "A Ragdoll cat eating from the PurrFeeder Premium on a marble floor", "detail": "Close-up of the Premium's multi-layer seals and weighing base"},
        },
    },

    # ------------------------------------------------------------------ 11 基础款
    11: {
        "zh": {
            "eyebrow": "基础入门 · 大按键超简单",
            "tagline": "按键够大，爸妈学一遍就会用",
            "summary": "顶部大按键面板，不用看说明书也能上手；只保留最实用的定时定量功能，给柴犬这类中小型犬安排早晚两餐，定好就不用管。",
            "stats": [("大按键", "顶部面板"), ("双餐", "早晚定时"), ("3L 以下", "粮仓容量")],
            "highlights": [
                {"icon": "power", "title": "顶部大按键", "desc": "按键大、标识清楚，老人也能轻松操作。"},
                {"icon": "clock", "title": "定时定量", "desc": "早晚两顿固定份量，定好就不用管。"},
                {"icon": "shield", "title": "功能简单", "desc": "不花哨，只留最常用的喂食功能。"},
                {"icon": "clean", "title": "抽屉式粮仓", "desc": "一拉即开，加粮清洗都省事。"},
            ],
            "showcase": [
                {"img": "images/story/p11-detail.jpg", "tag": "细节 01", "title": "顶部大按键面板",
                 "desc": "面板只在顶部，按键宽大，图标直观，不看说明书也能按明白。",
                 "bullets": ["大按键配清晰图标，无需文字说明", "一键切换出粮份量，老人也会用", "面板位于顶部，狗狗扒不到"]},
                {"img": "images/story/p11-scene.jpg", "tag": "场景 02", "title": "玄关里的柴犬饭点",
                 "desc": "柴犬守在玄关双碗前等饭，早晚两顿准时又省心。",
                 "bullets": ["适合父母家、首次使用智能喂食器的家庭", "双碗设计，一碗粮一碗水", "操作简单，出差前教一遍就能托付"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-11"), ("适用宠物", "犬"), ("适用家庭", "单宠"),
                      ("粮仓容量", "3L 以下"), ("操作方式", "顶部大按键面板"), ("碗体配置", "双碗"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "双碗食盆 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "老人用起来复杂吗？", "a": "不复杂。顶部只有几个大按键，图标直观，教一遍就会。"},
                {"q": "能连手机吗？", "a": "支持 Wi-Fi 连接，但核心的定时定量按键操作完全不需要手机也能完成。"},
                {"q": "适合什么狗？", "a": "适合柴犬、泰迪等中小型犬，按早晚两顿设定即可。"},
            ],
            "scene_tags": ["父母家", "首次使用", "中小型犬", "操作简单"],
            "alts": {"scene": "玄关里柴犬低头在 PurrFeeder 基础款双碗前进食", "detail": "基础款顶部大按键面板与双碗特写"},
        },
        "en": {
            "eyebrow": "Everyday basic · Big buttons, simple setup",
            "tagline": "Buttons big enough for parents to learn in one go",
            "summary": "A large-button panel on top means you can run it without reading the manual. It keeps only the essentials—timed, portioned meals—so a Shiba and other small-to-medium dogs get breakfast and dinner sorted and you never think about it again.",
            "stats": [("Big buttons", "Top panel"), ("2 meals", "Morning & evening"), ("Under 3L", "Bin capacity")],
            "highlights": [
                {"icon": "power", "title": "Big top buttons", "desc": "Large buttons with clear icons—easy for grandparents too."},
                {"icon": "clock", "title": "Timed portions", "desc": "Fixed breakfast and dinner portions; set it and forget it."},
                {"icon": "shield", "title": "No frills", "desc": "Only the most useful feeding features, nothing extra."},
                {"icon": "clean", "title": "Slide-out bin", "desc": "One pull opens it—refilling and washing are effortless."},
            ],
            "showcase": [
                {"img": "images/story/p11-detail.jpg", "tag": "Detail 01", "title": "Big-button top panel",
                 "desc": "Controls sit on top with wide buttons and intuitive icons you can figure out without a manual.",
                 "bullets": ["Oversized buttons with clear icons, no reading required", "One press switches portion size—grandparents can use it", "Top placement stays out of reach of curious dogs"]},
                {"img": "images/story/p11-scene.jpg", "tag": "Scene 02", "title": "Dinner time for the Shiba in the entryway",
                 "desc": "The Shiba waits by the twin bowls in the entryway—breakfast and dinner arrive right on time.",
                 "bullets": ["Ideal for parents' homes and first-time smart feeder users", "Twin bowls hold kibble and water", "Simple enough to hand over before a trip after one lesson"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-11"), ("For pets", "Dogs"), ("Household", "Single pet"),
                      ("Bin capacity", "Under 3L"), ("Controls", "Large top button panel"), ("Bowls", "Twin bowls"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Twin bowl tray ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Is it hard for elderly users?", "a": "Not at all. A handful of big buttons with clear icons on top—one lesson is enough."},
                {"q": "Does it connect to a phone?", "a": "It supports Wi-Fi, but the core timed feeding works fully with the buttons alone, no phone needed."},
                {"q": "Which dogs is it for?", "a": "Shibas, Toy Poodles and other small-to-medium dogs—just set breakfast and dinner."},
            ],
            "scene_tags": ["Parents' homes", "First-time users", "Small & medium dogs", "Simple operation"],
            "alts": {"scene": "A Shiba Inu eating from the twin bowls of the PurrFeeder Basic in an entryway", "detail": "Close-up of the Basic's large top button panel and twin bowls"},
        },
    },

    # ------------------------------------------------------------------ 12 升级款（已下架）
    12: {
        "zh": {
            "eyebrow": "经典升级 · 防潮粮仓 + 静音电机（已停产）",
            "tagline": "靠海也不怕潮，粮放十天依旧酥脆",
            "summary": "升级款把防潮粮仓和静音电机装进同一台机器：顶盖密封圈加防潮粮仓壁，沿海潮湿天气里粮放十天还是脆的；电机比老款安静很多，单宠多宠都合适。",
            "stats": [("防潮", "密封粮仓"), ("静音", "升级电机"), ("3–5L", "粮仓容量")],
            "highlights": [
                {"icon": "seal", "title": "防潮粮仓", "desc": "顶盖密封圈加厚仓壁，隔绝潮气。"},
                {"icon": "mute", "title": "静音电机", "desc": "比老款电机安静很多，两只猫围着吃也不慌。"},
                {"icon": "clock", "title": "定时定量", "desc": "多餐计划自动执行，单宠多宠都合适。"},
                {"icon": "clean", "title": "可拆洗顶盖", "desc": "顶盖与密封圈可拆洗，防潮更持久。"},
            ],
            "showcase": [
                {"img": "images/story/p12-detail.jpg", "tag": "细节 01", "title": "顶盖密封圈与防潮粮仓",
                 "desc": "顶盖一圈密封圈加防潮仓壁，把潮气挡在粮仓外面。",
                 "bullets": ["加厚密封圈，开合多次也不松", "防潮粮仓壁减少结露，靠海也适用", "密封圈可拆洗，长期保持密封效果"]},
                {"img": "images/story/p12-scene.jpg", "tag": "场景 02", "title": "海景窗边的英短",
                 "desc": "靠海的家里，英短在窗边吃粮，粮仓里的粮十天后依然酥脆。",
                 "bullets": ["适合沿海、梅雨季等潮湿地区的家庭", "静音电机夜里出粮不扰眠", "单宠多宠都能按计划出粮"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-12"), ("适用宠物", "猫 / 小型犬"), ("适用家庭", "单宠 / 多宠"),
                      ("粮仓容量", "3–5L"), ("核心配置", "防潮粮仓 + 静音电机"), ("销售状态", "已停产 · 仅限存量"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "食盆 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "为什么显示已下架？", "a": "升级款是旧款，已停产，页面保留给老用户查参数与配件对照。"},
                {"q": "防潮效果真的明显吗？", "a": "顶盖密封圈加防潮仓壁，沿海潮湿地区粮放十天仍然酥脆。"},
                {"q": "电机安静吗？", "a": "比老款电机安静很多，两只猫围着机器吃也不受影响。"},
            ],
            "scene_tags": ["沿海地区", "潮湿气候", "静音需求", "多宠家庭"],
            "alts": {"scene": "海景窗边一只英短在 PurrFeeder 升级款前进食", "detail": "升级款顶盖密封圈与防潮粮仓特写"},
        },
        "en": {
            "eyebrow": "Classic upgrade · Moisture-proof bin + quiet motor (discontinued)",
            "tagline": "By the coast too—still crisp after ten days",
            "summary": "The Plus packs a moisture-proof bin and a quiet motor into one machine: the lid sealing ring and moisture-proof walls keep kibble crisp for ten days even in humid coastal weather. The motor is far quieter than older models and suits single- or multi-pet homes.",
            "stats": [("Moisture-proof", "Sealed bin"), ("Quiet", "Upgraded motor"), ("3–5L", "Bin capacity")],
            "highlights": [
                {"icon": "seal", "title": "Moisture-proof bin", "desc": "Thickened lid seal and bin walls keep damp air out."},
                {"icon": "mute", "title": "Quiet motor", "desc": "Much quieter than older motors—calm even with two cats nearby."},
                {"icon": "clock", "title": "Timed portions", "desc": "Multi-meal schedules run automatically for single or multiple pets."},
                {"icon": "clean", "title": "Washable lid", "desc": "Lid and gasket come apart to wash, keeping the seal at its best."},
            ],
            "showcase": [
                {"img": "images/story/p12-detail.jpg", "tag": "Detail 01", "title": "Lid gasket and moisture-proof bin",
                 "desc": "A ring of sealing rubber plus moisture-proof walls keeps humid air outside the bin.",
                 "bullets": ["Thickened gasket stays snug after repeated opening", "Moisture-proof walls reduce condensation—works by the sea", "Gasket removes for washing to keep sealing power"]},
                {"img": "images/story/p12-scene.jpg", "tag": "Scene 02", "title": "A British Shorthair by the sea view",
                 "desc": "In a home by the coast, a British Shorthair eats by the window—kibble in the bin is still crisp ten days later.",
                 "bullets": ["Good for coastal and rainy-season homes", "Quiet night dispensing won't wake you", "Feeds single or multiple pets on schedule"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-12"), ("For pets", "Cats / small dogs"), ("Household", "Single / multi-pet"),
                      ("Bin capacity", "3–5L"), ("Key features", "Moisture-proof bin + quiet motor"), ("Status", "Discontinued · limited stock"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Food bowl ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Why does it show as off-shelf?", "a": "The Plus is an older model that has been discontinued; the page stays up for existing owners to check specs and accessories."},
                {"q": "Is the moisture-proofing really noticeable?", "a": "With the lid gasket and moisture-proof walls, kibble stays crisp for ten days even in humid coastal areas."},
                {"q": "Is the motor quiet?", "a": "Much quieter than earlier motors—two cats eating beside it won't be bothered."},
            ],
            "scene_tags": ["Coastal areas", "Humid climates", "Quiet operation", "Multi-pet homes"],
            "alts": {"scene": "A British Shorthair eating from the PurrFeeder Plus by a sea-view window", "detail": "Close-up of the Plus lid gasket and moisture-proof bin"},
        },
    },

    # ------------------------------------------------------------------ 13 小型犬款（已下架）
    13: {
        "zh": {
            "eyebrow": "小型犬专属 · 小颗粒出粮口（已停产）",
            "tagline": "小颗粒慢慢落，小狗不吓到也不呛到",
            "summary": "出粮口收窄到适合小颗粒犬粮，腊肠、幼犬的小颗粒粮出得顺不卡；每次只落一小把，不会一次倒出一大堆把小狗吓到。",
            "stats": [("小颗粒", "专用出粮口"), ("少量", "防呛防惊"), ("3–5L", "粮仓容量")],
            "highlights": [
                {"icon": "scale", "title": "小颗粒出粮口", "desc": "收窄出粮口，小颗粒犬粮顺畅不卡。"},
                {"icon": "heart", "title": "幼犬也适用", "desc": "落粮量小，刚断奶的小狗也不会被吓到。"},
                {"icon": "clock", "title": "少食多餐", "desc": "一天 3–4 顿小份量，贴合小狗消化节奏。"},
                {"icon": "bowl", "title": "低口浅碗", "desc": "浅碗设计，短腿小狗也能轻松够到。"},
            ],
            "showcase": [
                {"img": "images/story/p13-detail.jpg", "tag": "细节 01", "title": "细颗粒落粮特写",
                 "desc": "收窄后的出粮口一次只放一小把，细颗粒落得又稳又匀。",
                 "bullets": ["出粮口口径适配 3–6mm 小颗粒犬粮", "每次出粮量小，狗狗不急不呛", "出粮口可拆下清理碎屑"]},
                {"img": "images/story/p13-scene.jpg", "tag": "场景 02", "title": "地毯上的腊肠幼犬",
                 "desc": "腊肠幼犬在地毯上轻松吃到小颗粒狗粮，碗口高度刚好。",
                 "bullets": ["适合腊肠、吉娃娃、幼犬等小体型犬", "浅碗加低出口，短腿不用踮脚", "小份量多次，幼犬肠胃更舒服"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-13"), ("适用宠物", "小型犬 / 幼犬"), ("适用家庭", "单宠"),
                      ("粮仓容量", "3–5L"), ("出粮口", "小颗粒专用口"), ("碗体配置", "低口浅碗"), ("销售状态", "已停产 · 仅限存量")],
            "box": ["主机 ×1", "低口浅碗 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "什么颗粒能出？", "a": "适合 3–6mm 的小颗粒犬粮，颗粒过大可能出粮不顺。"},
                {"q": "刚断奶的小狗能用吗？", "a": "可以。出粮口小、每份量少，不会一次倒出一大堆。"},
                {"q": "为什么已下架？", "a": "小型犬款是旧款，已停产，页面保留供对照参数与配件。"},
            ],
            "scene_tags": ["小型犬", "幼犬", "小颗粒粮", "短腿犬种"],
            "alts": {"scene": "地毯上一只腊肠幼犬在 PurrFeeder 小型犬款前进食", "detail": "小型犬款细颗粒落粮特写"},
        },
        "en": {
            "eyebrow": "For small dogs · Fine-kibble outlet (discontinued)",
            "tagline": "Tiny kibble, gentle drops—no fright, no choking",
            "summary": "The outlet is narrowed for fine kibble: small-breed food flows smoothly without jams. Each drop is just a small handful, so a newly weaned puppy isn't startled by an avalanche of food.",
            "stats": [("Fine kibble", "Dedicated outlet"), ("Small drops", "Gentle on puppies"), ("3–5L", "Bin capacity")],
            "highlights": [
                {"icon": "scale", "title": "Fine-kibble outlet", "desc": "Narrowed chute lets small kibble flow without jamming."},
                {"icon": "heart", "title": "Puppy friendly", "desc": "Small drops won't startle a newly weaned puppy."},
                {"icon": "clock", "title": "Small frequent meals", "desc": "3–4 small portions a day suit a small dog's digestion."},
                {"icon": "bowl", "title": "Low shallow bowl", "desc": "Shallow bowl lets short-legged dogs reach comfortably."},
            ],
            "showcase": [
                {"img": "images/story/p13-detail.jpg", "tag": "Detail 01", "title": "Fine kibble close-up",
                 "desc": "The narrowed outlet releases just a small handful at a time—steady and even.",
                 "bullets": ["Outlet fits 3–6 mm small-breed kibble", "Small portions keep dogs from gulping or choking", "Outlet detaches for clearing crumbs"]},
                {"img": "images/story/p13-scene.jpg", "tag": "Scene 02", "title": "A Dachshund puppy on the rug",
                 "desc": "A Dachshund puppy eats fine kibble comfortably on the rug—the bowl sits at just the right height.",
                 "bullets": ["Suits Dachshunds, Chihuahuas and puppies", "Low bowl and outlet mean short legs don't stretch", "Small frequent portions are easier on puppy tummies"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-13"), ("For pets", "Small dogs / puppies"), ("Household", "Single pet"),
                      ("Bin capacity", "3–5L"), ("Outlet", "Fine-kibble chute"), ("Bowl", "Low shallow bowl"), ("Status", "Discontinued · limited stock")],
            "box": ["Main unit ×1", "Low shallow bowl ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "What kibble size works?", "a": "3–6 mm small-breed kibble; larger pieces may not feed smoothly."},
                {"q": "Can a newly weaned puppy use it?", "a": "Yes—the small outlet and small portions mean no big pile of food all at once."},
                {"q": "Why is it off-shelf?", "a": "The Small Dog model is discontinued; the page stays for specs and accessory reference."},
            ],
            "scene_tags": ["Small dogs", "Puppies", "Fine kibble", "Short-legged breeds"],
            "alts": {"scene": "A Dachshund puppy eating from the PurrFeeder Small Dog on a rug", "detail": "Close-up of fine kibble dropping from the Small Dog feeder"},
        },
    },

    # ------------------------------------------------------------------ 14 双猫款
    14: {
        "zh": {
            "eyebrow": "双猫家庭 · 左右独立定量",
            "tagline": "胖的少吃，瘦的多吃，各吃各的那碗",
            "summary": "猫耳款升级成双碗：左右食盆独立出粮、独立定量，胖猫那份少一点、瘦猫那份多一点；两只猫再也不用隔开喂，偷吃问题一次解决。",
            "stats": [("双碗", "猫耳造型"), ("独立定量", "左右分开设"), ("5L+", "粮仓容量")],
            "highlights": [
                {"icon": "cat", "title": "双碗猫耳款", "desc": "两只圆润猫耳顶盖，左右各一只独立食盆。"},
                {"icon": "scale", "title": "左右独立定量", "desc": "胖猫减量、瘦猫加量，各自设定份量。"},
                {"icon": "bowl", "title": "防偷吃分食", "desc": "两个碗分开出粮，老大再也偷不到小的那份。"},
                {"icon": "seal", "title": "大粮仓锁鲜", "desc": "5L 以上粮仓加密封顶盖，多猫家庭少补粮。"},
            ],
            "showcase": [
                {"img": "images/story/p14-detail.jpg", "tag": "细节 01", "title": "左右独立食盆出粮",
                 "desc": "左右两个食盆各自连着独立出粮通道，份量分开算，互不干扰。",
                 "bullets": ["左右出粮通道独立，互不影响", "每个食盆可单独拆下冲洗", "猫耳顶盖扣合密封，防潮防尘"]},
                {"img": "images/story/p14-scene.jpg", "tag": "场景 02", "title": "两只猫的同桌饭",
                 "desc": "两只猫并排在各自主场吃饭，老大吃它的，小猫吃它的。",
                 "bullets": ["解决多猫家庭抢食、偷吃的老问题", "绝育后需要控重的那只可以单独减量", "两碗间距合适，两猫并排不打架"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-14"), ("适用宠物", "猫"), ("适用家庭", "双猫 / 多猫"),
                      ("粮仓容量", "5L 以上"), ("碗体配置", "双碗（猫耳造型）"), ("分餐方式", "左右独立定量"), ("无线连接", "Wi-Fi 2.4GHz")],
            "box": ["主机 ×1", "猫耳双碗食盆 ×2", "独立分餐出粮组件 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "两只猫份量能不一样吗？", "a": "可以。左右碗分别设定份量，胖的那只少喂、瘦的那只多喂。"},
                {"q": "老大还会偷吃吗？", "a": "两个碗分开出粮并留有间距，抢食偷吃的机会小了很多。"},
                {"q": "粮仓够两只猫吃多久？", "a": "5L 以上粮仓，两只成年猫大概可以吃两到三周。"},
            ],
            "scene_tags": ["双猫家庭", "多猫家庭", "绝育控重", "防偷吃"],
            "alts": {"scene": "两只猫并排站在 PurrFeeder 双猫款的两个食盆前分食", "detail": "双猫款左右独立食盆出粮特写"},
        },
        "en": {
            "eyebrow": "Two-cat homes · Independent left/right portions",
            "tagline": "Less for the chubby one, more for the thin one—each has a bowl",
            "summary": "The cat-ear model grows into twin bowls: left and right bowls dispense and portion independently, so the heavier cat gets less and the thinner cat gets more. No more feeding cats in separate rooms—food stealing is solved in one go.",
            "stats": [("Twin bowls", "Cat-ear design"), ("Independent", "Portions per bowl"), ("5L+", "Bin capacity")],
            "highlights": [
                {"icon": "cat", "title": "Twin-bowl cat-ear model", "desc": "Two rounded cat-ear lids over independent left and right bowls."},
                {"icon": "scale", "title": "Independent portions", "desc": "Trim for the heavy cat, top up for the thin one—set each bowl."},
                {"icon": "bowl", "title": "Anti-stealing split", "desc": "Bowls dispense separately, so the boss cat can't steal the kitten's share."},
                {"icon": "seal", "title": "Big sealed bin", "desc": "A 5L+ bin with sealed lid means fewer refills for multi-cat homes."},
            ],
            "showcase": [
                {"img": "images/story/p14-detail.jpg", "tag": "Detail 01", "title": "Independent bowl dispensing",
                 "desc": "Each bowl has its own dispensing channel, with separate portions that don't interfere.",
                 "bullets": ["Left and right channels run independently", "Each bowl lifts off for rinsing separately", "Cat-ear lid snaps shut to keep out moisture and dust"]},
                {"img": "images/story/p14-scene.jpg", "tag": "Scene 02", "title": "Two cats, one table",
                 "desc": "Two cats eat side by side at their own bowls—the boss has theirs, the kitten has theirs.",
                 "bullets": ["Solves guarding and stealing in multi-cat homes", "Neutered cats on weight control can be portioned separately", "Bowl spacing lets two cats eat without squabbles"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-14"), ("For pets", "Cats"), ("Household", "Two or more cats"),
                      ("Bin capacity", "Over 5L"), ("Bowls", "Twin bowls (cat-ear design)"), ("Split feeding", "Independent left/right portions"), ("Wireless", "Wi-Fi 2.4GHz")],
            "box": ["Main unit ×1", "Cat-ear twin bowls ×2", "Independent split-feeding module ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Can the two cats get different amounts?", "a": "Yes. Each bowl has its own portion setting—give the heavier cat less and the thinner cat more."},
                {"q": "Will the boss cat still steal food?", "a": "With separate dispensing and spacing between bowls, stealing is much harder."},
                {"q": "How long does the bin last for two cats?", "a": "Over 5 L lasts roughly two to three weeks for two adult cats."},
            ],
            "scene_tags": ["Two-cat homes", "Multi-cat homes", "Neutered weight control", "Anti-stealing"],
            "alts": {"scene": "Two cats eating side by side from the twin bowls of the PurrFeeder Twin Cat", "detail": "Close-up of the Twin Cat's independent left and right bowls dispensing"},
        },
    },

    # ------------------------------------------------------------------ 15 入门款（已下架）
    15: {
        "zh": {
            "eyebrow": "入门价位 · 新手第一台（已停产）",
            "tagline": "第一台喂食器，该有的功能它都有",
            "summary": "入门款把价格压到最低，定时定量出粮依然很准：学生党、新手养猫预算有限，也能让猫按时吃上饭，出门上课不用惦记猫饿着。",
            "stats": [("$59", "入门价位"), ("3L 以下", "粮仓容量"), ("定时定量", "准点出粮")],
            "highlights": [
                {"icon": "scale", "title": "入门价位", "desc": "预算有限也能用上定时定量喂食。"},
                {"icon": "clock", "title": "准点出粮", "desc": "定时定量很准，出门上课不怕猫饿着。"},
                {"icon": "cat", "title": "简洁机身", "desc": "白色简洁造型，小房间放着不违和。"},
                {"icon": "clean", "title": "好拆好洗", "desc": "粮仓与食盆一拆就下，清洗不费事。"},
            ],
            "showcase": [
                {"img": "images/story/p15-detail.jpg", "tag": "细节 01", "title": "简洁机身与单碗",
                 "desc": "白色简洁机身配单碗，功能都在最需要的地方。",
                 "bullets": ["单碗设计，结构简单不易坏", "粮仓可整体取下清洗", "小容量一次吃完，粮不积压"]},
                {"img": "images/story/p15-scene.jpg", "tag": "场景 02", "title": "学生公寓窗边的白猫",
                 "desc": "窗边的小桌上放着一台入门款，白猫到点就来吃饭。",
                 "bullets": ["适合学生公寓、单身上班族等新手家庭", "价格友好，坏了也不心疼", "小份量定时，猫不会一次吃撑"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-15"), ("适用宠物", "猫 / 小型犬"), ("适用家庭", "单宠"),
                      ("粮仓容量", "3L 以下"), ("机身特点", "简洁入门机身"), ("碗体配置", "单碗"), ("销售状态", "已停产 · 仅限存量")],
            "box": ["主机 ×1", "食盆 ×1", "电源适配器 ×1", "快速入门指南 ×1"],
            "faq": [
                {"q": "便宜会不会不精准？", "a": "定时定量依然准确，入门款只是砍掉了多余功能，核心喂食不打折。"},
                {"q": "为什么显示已下架？", "a": "入门款是旧款，已停产，页面保留供应对照参数。"},
                {"q": "适合什么宠物？", "a": "单只成年猫或小型犬都合适，粮仓容量适合一次一周左右的加粮。"},
            ],
            "scene_tags": ["学生党", "新手养猫", "预算有限", "小公寓"],
            "alts": {"scene": "学生公寓窗边小桌上放着 PurrFeeder 入门款，一只白猫在旁进食", "detail": "入门款简洁机身与单碗特写"},
        },
        "en": {
            "eyebrow": "Entry price · First feeder for beginners (discontinued)",
            "tagline": "Your first feeder—everything it needs to have",
            "summary": "The Entry keeps the price as low as it gets while timed, portioned meals stay accurate. Students and new cat parents on a budget can still keep their cat fed on time and stop worrying during class.",
            "stats": [("$59", "Entry price"), ("Under 3L", "Bin capacity"), ("Timed", "Accurate portions")],
            "highlights": [
                {"icon": "scale", "title": "Entry price", "desc": "Smart timed feeding on a tight budget."},
                {"icon": "clock", "title": "On-time meals", "desc": "Accurate timed portions—no worry while you're in class."},
                {"icon": "cat", "title": "Clean white body", "desc": "Simple white design blends into small rooms."},
                {"icon": "clean", "title": "Easy teardown", "desc": "Bin and bowl pull off in a snap for washing."},
            ],
            "showcase": [
                {"img": "images/story/p15-detail.jpg", "tag": "Detail 01", "title": "Simple body, single bowl",
                 "desc": "A clean white body and a single bowl—every feature sits where it's needed.",
                 "bullets": ["Single-bowl design—simple and durable", "Whole bin lifts off for rinsing", "Small capacity is eaten fresh, never stockpiled"]},
                {"img": "images/story/p15-scene.jpg", "tag": "Scene 02", "title": "A white cat by a student apartment window",
                 "desc": "An Entry sits on the little table by the window; the white cat shows up on time for dinner.",
                 "bullets": ["Made for student apartments and solo workers", "Budget-friendly—no heartbreak if it wears out", "Small portions keep cats from overeating"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-15"), ("For pets", "Cats / small dogs"), ("Household", "Single pet"),
                      ("Bin capacity", "Under 3L"), ("Body", "Simple entry body"), ("Bowl", "Single bowl"), ("Status", "Discontinued · limited stock")],
            "box": ["Main unit ×1", "Food bowl ×1", "Power adapter ×1", "Quick start guide ×1"],
            "faq": [
                {"q": "Is it less accurate because it's cheap?", "a": "Timed portions stay accurate—the Entry simply drops extra features, not core feeding."},
                {"q": "Why is it off-shelf?", "a": "The Entry is an older model that has been discontinued; the page remains for spec reference."},
                {"q": "What pets is it for?", "a": "A single adult cat or small dog—the bin holds roughly a week of meals."},
            ],
            "scene_tags": ["Students", "New cat parents", "Budget-conscious", "Small apartments"],
            "alts": {"scene": "The PurrFeeder Entry on a small student apartment window table with a white cat eating nearby", "detail": "Close-up of the Entry's simple white body and single bowl"},
        },
    },

    # ------------------------------------------------------------------ 16 不锈钢双碗配件
    16: {
        "zh": {
            "eyebrow": "多宠必备 · 304 不锈钢双碗",
            "tagline": "把原装碗换成一对，两只猫各占一边",
            "summary": "304 不锈钢双碗替换原装食盆，多宠家庭分碗不抢食；厚实的拉丝钢身没有异味、拆洗方便，卡扣装回机器稳稳当当。",
            "stats": [("304", "食品级不锈钢"), ("双碗", "分碗不抢食"), ("卡扣", "原位替换")],
            "highlights": [
                {"icon": "bowl", "title": "304 不锈钢", "desc": "食品级拉丝钢材，无异味、不易滋生细菌。"},
                {"icon": "paw", "title": "多宠分碗", "desc": "两只猫各占一边，抢食明显减少。"},
                {"icon": "clean", "title": "易拆易洗", "desc": "拆下来水冲即可，装回卡扣很稳。"},
                {"icon": "shield", "title": "厚实耐用", "desc": "加厚钢身，长期使用不变形。"},
            ],
            "showcase": [
                {"img": "images/story/p16-detail.jpg", "tag": "细节 01", "title": "304 拉丝与卡扣",
                 "desc": "碗沿圆润不割嘴，碗底卡扣与机器严丝合缝。",
                 "bullets": ["拉丝内壁，不挂油不存味", "碗底卡扣对准按压即可装好", "厚实碗身，猫拱不动也翻不了"]},
                {"img": "images/story/p16-scene.jpg", "tag": "场景 02", "title": "厨房台面上的双碗",
                 "desc": "换上新双碗，猫在台面前慢慢吃，旁边喂食器安安静静。",
                 "bullets": ["适配 PurrFeeder 双碗位主机", "两只猫各吃各的，不再守着一个碗", "不锈钢耐高温，可放洗碗机"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-16"), ("材质", "304 食品级不锈钢"), ("配置", "双碗 ×2"),
                      ("安装方式", "碗底卡扣原位替换"), ("清洁方式", "水洗 / 洗碗机"), ("适配机型", "PurrFeeder 双碗位主机"), ("适用宠物", "猫 / 犬")],
            "box": ["304 不锈钢食碗 ×2", "双碗托盘 ×1", "安装说明 ×1"],
            "faq": [
                {"q": "能装到哪些主机上？", "a": "适配 PurrFeeder 双碗位主机，碗底卡扣与原装位一致。"},
                {"q": "不锈钢会有铁味吗？", "a": "304 食品级不锈钢无异味，冲洗后即可使用。"},
                {"q": "可以进洗碗机吗？", "a": "可以，两只钢碗都能放进洗碗机清洗。"},
            ],
            "scene_tags": ["多宠家庭", "替换配件", "易清洗", "防抢食"],
            "alts": {"scene": "厨房台面上 PurrFeeder 不锈钢双碗与喂食器旁的猫", "detail": "304 不锈钢双碗拉丝内壁与卡扣特写"},
        },
        "en": {
            "eyebrow": "Multi-pet essential · 304 stainless twin bowls",
            "tagline": "Swap in a pair so each cat gets a side",
            "summary": "These 304 stainless twin bowls replace the stock bowl so multi-pet homes can feed side by side without guarding. Thick brushed steel carries no odors, washes easily and clicks back onto the feeder securely.",
            "stats": [("304", "Food-grade steel"), ("Twin bowls", "No more guarding"), ("Clip-in", "Direct replacement")],
            "highlights": [
                {"icon": "bowl", "title": "304 stainless steel", "desc": "Food-grade brushed steel—no odors, resists bacteria."},
                {"icon": "paw", "title": "One side per pet", "desc": "Two cats each take a side; food guarding drops noticeably."},
                {"icon": "clean", "title": "Easy off, easy wash", "desc": "Pop them off to rinse and click them back firmly."},
                {"icon": "shield", "title": "Thick and durable", "desc": "Reinforced steel walls hold their shape over years."},
            ],
            "showcase": [
                {"img": "images/story/p16-detail.jpg", "tag": "Detail 01", "title": "Brushed 304 and clips",
                 "desc": "Rounded rims are gentle on mouths, and the base clips fit the feeder precisely.",
                 "bullets": ["Brushed interior resists grease and lingering smells", "Line up the base clip and press to seat", "Heavy walls stay put against nudging cats"]},
                {"img": "images/story/p16-scene.jpg", "tag": "Scene 02", "title": "Twin bowls on the kitchen counter",
                 "desc": "With the new twin bowls installed, the cat dines calmly while the feeder sits quietly beside them.",
                 "bullets": ["Fits PurrFeeder twin-bowl feeders", "Each cat has its own side instead of guarding one bowl", "Heat-safe stainless steel is dishwasher friendly"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-16"), ("Material", "304 food-grade stainless steel"), ("Set", "Twin bowls ×2"),
                      ("Installation", "Clip-in base replacement"), ("Cleaning", "Hand wash / dishwasher"), ("Fits", "PurrFeeder twin-bowl feeders"), ("For pets", "Cats / dogs")],
            "box": ["304 stainless bowls ×2", "Twin bowl tray ×1", "Installation sheet ×1"],
            "faq": [
                {"q": "Which feeders does it fit?", "a": "PurrFeeder twin-bowl feeders—the base clips match the original seats."},
                {"q": "Does the steel have a metallic smell?", "a": "304 food-grade steel is odorless; just rinse before first use."},
                {"q": "Is it dishwasher safe?", "a": "Yes, both steel bowls can go into the dishwasher."},
            ],
            "scene_tags": ["Multi-pet homes", "Replacement parts", "Easy cleaning", "Anti-guarding"],
            "alts": {"scene": "The PurrFeeder stainless twin bowls on a kitchen counter with a cat beside the feeder", "detail": "Close-up of the 304 twin bowls' brushed interior and clips"},
        },
    },
# ------------------------------------------------------------------ 17 陶瓷慢食碗
    17: {
        "zh": {
            "eyebrow": "慢食护胃 · 陶瓷凸点碗",
            "tagline": "两分钟的狼吞，拉长成七分钟的细嚼",
            "summary": "碗底一圈陶瓷凸点让狗狗绕着舔食，一顿饭从两分钟吃到七分钟；陶瓷碗身分量够沉，狗狗拱来拱去也推不动、打不翻。",
            "stats": [("3.5×", "延长进食时间"), ("陶瓷", "加厚碗身"), ("防滑", "宽底稳当")],
            "highlights": [
                {"icon": "bowl", "title": "陶瓷慢食凸点", "desc": "凸点纹路让狗绕圈进食，放慢吞咽节奏。"},
                {"icon": "shield", "title": "重身防推", "desc": "比塑料慢食碗重得多，狗推不动也不打翻。"},
                {"icon": "heart", "title": "护胃防胀气", "desc": "细嚼慢咽，减少饭后打嗝、呛噎和胃胀。"},
                {"icon": "clean", "title": "釉面好清洗", "desc": "釉面光滑不挂油，冲一冲就干净。"},
            ],
            "showcase": [
                {"img": "images/story/p17-detail.jpg", "tag": "细节 01", "title": "俯拍慢食凸点纹路",
                 "desc": "从上方看，一圈圈凸点把粮分成小格，狗狗只能一口一口绕着吃。",
                 "bullets": ["凸点高低错落，粮不堆积，狗必须慢舔", "陶瓷一体成型，无接缝不藏污", "碗底防滑，舔食时不会满屋跑"]},
                {"img": "images/story/p17-scene.jpg", "tag": "场景 02", "title": "厨房地板上的比格犬",
                 "desc": "比格犬趴在慢食碗前慢慢吃，一顿饭花了七分钟才舔干净。",
                 "bullets": ["适合吃饭过急、容易噎到或胀气的狗", "陶瓷重量稳，比格这类爱拱的狗也推不动", "比塑料慢食碗更耐咬、更好洗"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-17"), ("材质", "食品级陶瓷"), ("容量", "约 350ml"),
                      ("设计", "慢食凸点纹路"), ("碗底", "宽底防滑"), ("清洁方式", "水洗 / 洗碗机"), ("适用宠物", "犬")],
            "box": ["陶瓷慢食碗 ×1", "使用说明 ×1"],
            "faq": [
                {"q": "慢食碗真的有用吗？", "a": "凸点让狗必须绕着舔，用户实测一顿饭从两分钟延长到七分钟左右。"},
                {"q": "狗狗会把它掀翻吗？", "a": "陶瓷碗身分量足，加上宽底防滑，正常进食推不动也打不翻。"},
                {"q": "能放洗碗机吗？", "a": "陶瓷釉面耐洗，可以洗碗机清洗，也可直接手洗。"},
            ],
            "scene_tags": ["进食过急", "护胃防胀", "中大型犬", "爱拱碗的狗"],
            "alts": {"scene": "厨房地板上比格犬低头吃 PurrFeeder 陶瓷慢食碗里的狗粮", "detail": "陶瓷慢食碗俯拍：凸点纹路特写"},
        },
        "en": {
            "eyebrow": "Slow feeding · Ceramic bump bowl",
            "tagline": "Turn a two-minute gulp into seven minutes of chewing",
            "summary": "A ring of ceramic bumps makes dogs lick around the bowl, stretching a meal from two minutes to seven. The ceramic body is heavy enough that rooting dogs can't push or tip it.",
            "stats": [("3.5×", "Longer mealtime"), ("Ceramic", "Thick body"), ("Non-slip", "Wide, steady base")],
            "highlights": [
                {"icon": "bowl", "title": "Ceramic slow-feeding bumps", "desc": "Bumps make dogs eat in circles, slowing each swallow."},
                {"icon": "shield", "title": "Heavy, hard to push", "desc": "Far heavier than plastic slow bowls—won't slide or flip."},
                {"icon": "heart", "title": "Gentler on the stomach", "desc": "Slower chewing reduces hiccups, choking and bloating."},
                {"icon": "clean", "title": "Glazed and easy to wash", "desc": "Smooth glaze resists grease—just rinse clean."},
            ],
            "showcase": [
                {"img": "images/story/p17-detail.jpg", "tag": "Detail 01", "title": "Slow-feeding bumps from above",
                 "desc": "From overhead, rings of bumps divide the kibble into pockets so dogs have to lick around them.",
                 "bullets": ["Staggered bumps stop kibble piling up, forcing slow licks", "One-piece ceramic—no seams to trap grime", "Non-slip base keeps it in place while licking"]},
                {"img": "images/story/p17-scene.jpg", "tag": "Scene 02", "title": "A Beagle on the kitchen floor",
                 "desc": "The Beagle works slowly around the slow bowl, taking a full seven minutes to lick it clean.",
                 "bullets": ["Great for dogs that eat too fast, choke or bloat", "Ceramic weight stands firm against rooting Beagles", "More chew-resistant and easier to wash than plastic"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-17"), ("Material", "Food-grade ceramic"), ("Capacity", "Approx. 350 ml"),
                      ("Design", "Slow-feeding bump pattern"), ("Base", "Wide non-slip base"), ("Cleaning", "Hand wash / dishwasher"), ("For pets", "Dogs")],
            "box": ["Ceramic slow bowl ×1", "User guide ×1"],
            "faq": [
                {"q": "Does a slow bowl really work?", "a": "The bumps force a lick-around pace—owners measured mealtime going from two minutes to about seven."},
                {"q": "Can my dog flip it over?", "a": "The ceramic body is heavy with a wide non-slip base; normal eating won't budge or tip it."},
                {"q": "Is it dishwasher safe?", "a": "The glazed ceramic tolerates dishwashing and rinses easily by hand too."},
            ],
            "scene_tags": ["Fast eaters", "Digestive care", "Medium & large dogs", "Bowl pushers"],
            "alts": {"scene": "A Beagle eating from the PurrFeeder ceramic slow feeder on a kitchen floor", "detail": "Top-down close-up of the ceramic slow feeder's bump pattern"},
        },
    },

    # ------------------------------------------------------------------ 18 喂食器量杯勺
    18: {
        "zh": {
            "eyebrow": "取粮小工具 · 长柄带刻度",
            "tagline": "一勺一份，伸进粮袋也不脏手腕",
            "summary": "米白色磨砂量勺，手柄够长，伸到粮袋底部舀粮也不弄脏手腕；勺内壁有半勺和整勺两档刻度，一勺正好是一天两顿的量。",
            "stats": [("长柄", "深入粮袋"), ("两档刻度", "半勺 / 整勺"), ("磨砂", "好握不滑")],
            "highlights": [
                {"icon": "scoop", "title": "长手柄", "desc": "伸进粮袋底部舀粮，手腕不沾粮渣。"},
                {"icon": "scale", "title": "半勺 / 整勺刻度", "desc": "勺内壁简洁刻度线，一眼看出一份的量。"},
                {"icon": "sparkle", "title": "圆润勺口", "desc": "勺口圆滑好倒粮，往粮仓里倒不撒漏。"},
                {"icon": "clean", "title": "一体磨砂", "desc": "一体成型不藏污，水冲即净。"},
            ],
            "showcase": [
                {"img": "images/story/p18-detail.jpg", "tag": "细节 01", "title": "圆润勺口与刻度线",
                 "desc": "磨砂勺身配简洁刻度线，半勺整勺一眼分清。",
                 "bullets": ["刻度为简洁线条，不用凑近看数字", "圆角勺口倒粮顺滑，不挂在边沿", "尾端挂孔，用完可挂起收纳"]},
                {"img": "images/story/p18-scene.jpg", "tag": "场景 02", "title": "从粮袋舀一勺，倒进粮仓",
                 "desc": "打开深青色喂食器粮仓，舀一勺猫粮倒进去，转身就走不脏手。",
                 "bullets": ["日常给喂食器补粮、转换粮仓都好用", "手柄够长，伸到粮袋底部也不费劲", "用完一冲就干净，也能随手挂起来"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-18"), ("材质", "食品级磨砂 PP"), ("颜色", "米白色"),
                      ("功能刻度", "半勺 / 整勺"), ("手柄", "加长手柄带挂孔"), ("清洁方式", "水洗"), ("适用对象", "猫粮 / 狗粮 / 混合粮")],
            "box": ["量杯勺 ×1"],
            "faq": [
                {"q": "刻度精确到克吗？", "a": "刻度只有半勺和整勺两档，适合按份取粮，精确到克需要另配厨房秤。"},
                {"q": "能舀大颗粒狗粮吗？", "a": "勺口够大，常规猫粮和中小颗粒犬粮都能舀。"},
                {"q": "材质安全吗？", "a": "食品级磨砂 PP，无异味，放心接触宠物粮食。"},
            ],
            "scene_tags": ["日常补粮", "转换粮仓", "不脏手", "随手小工具"],
            "alts": {"scene": "米白色量勺从透明粮袋里舀起一勺猫粮，旁边是打开的深青色喂食器粮仓", "detail": "量勺圆润勺口、长手柄与勺内刻度线特写"},
        },
        "en": {
            "eyebrow": "Feeding helper · Long handle with marks",
            "tagline": "One scoop, one meal—and clean wrists even at the bottom of the bag",
            "summary": "A matte cream scoop with a handle long enough to reach the bottom of the bag without dirtying your wrist. Two lines inside mark a half scoop and a full scoop—one full scoop is exactly two meals a day.",
            "stats": [("Long handle", "Reaches into the bag"), ("2 marks", "Half / full scoop"), ("Matte", "Easy grip")],
            "highlights": [
                {"icon": "scoop", "title": "Long handle", "desc": "Reach the bottom of the bag without crumbs on your wrist."},
                {"icon": "scale", "title": "Half / full scoop marks", "desc": "Simple lines inside show one portion at a glance."},
                {"icon": "sparkle", "title": "Rounded mouth", "desc": "Smooth scoop mouth pours into the bin without spills."},
                {"icon": "clean", "title": "One-piece matte body", "desc": "No seams to trap grime—rinses clean in seconds."},
            ],
            "showcase": [
                {"img": "images/story/p18-detail.jpg", "tag": "Detail 01", "title": "Rounded mouth and measured lines",
                 "desc": "A matte body with simple marks lets you tell half from full at a glance.",
                 "bullets": ["Clean lined marks—no squinting at tiny numbers", "Rounded corners pour smoothly without clinging", "Hanging hole at the end for storage"]},
                {"img": "images/story/p18-scene.jpg", "tag": "Scene 02", "title": "Scoop from the bag, pour into the bin",
                 "desc": "Open the deep-teal food bin, pour in a scoop of kibble, and walk away with clean hands.",
                 "bullets": ["Handy for daily top-ups and switching bins", "Extra-long handle reaches the bag bottom easily", "Rinse clean and hang it up when done"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-18"), ("Material", "Food-grade matte PP"), ("Color", "Cream white"),
                      ("Marks", "Half / full scoop"), ("Handle", "Extended with hanging hole"), ("Cleaning", "Rinse with water"), ("For", "Cat kibble / dog kibble / mixes")],
            "box": ["Measuring scoop ×1"],
            "faq": [
                {"q": "Is it accurate to the gram?", "a": "It only marks half and full scoops—fine for portions; use a kitchen scale for gram precision."},
                {"q": "Can it scoop large dog kibble?", "a": "The mouth is roomy enough for regular cat kibble and small-to-medium dog kibble."},
                {"q": "Is the material safe?", "a": "Food-grade matte PP with no odor—safe for contact with pet food."},
            ],
            "scene_tags": ["Daily refills", "Switching bins", "Clean hands", "Handy tool"],
            "alts": {"scene": "A cream measuring scoop lifting kibble from a clear bag beside an open deep-teal feeder bin", "detail": "Close-up of the scoop's rounded mouth, long handle and measured lines"},
        },
    },

    # ------------------------------------------------------------------ 19 防潮干燥储粮桶
    19: {
        "zh": {
            "eyebrow": "密封防潮 · 可叠放储粮",
            "tagline": "潮气进不来，柜子里也没有怪味",
            "summary": "灰色方形密封储粮桶，桶口一圈密封圈把潮气挡在外面，搭配干燥剂更能保持粮食新鲜；两侧提手好搬，桶身还能两个叠放省空间。",
            "stats": [("密封", "防潮锁鲜"), ("可叠放", "省柜内空间"), ("提手", "两侧好搬")],
            "highlights": [
                {"icon": "seal", "title": "密封防潮", "desc": "桶口密封圈扣合，隔绝柜内潮气与异味。"},
                {"icon": "drop", "title": "配干燥剂", "desc": "可同时放入干燥剂，潮湿地区放一周还脆。"},
                {"icon": "layers", "title": "可叠放", "desc": "方形桶身可上下叠放，节省储物空间。"},
                {"icon": "box", "title": "半桶视窗", "desc": "开盖即可看到余量，补粮心里有数。"},
            ],
            "showcase": [
                {"img": "images/story/p19-detail.jpg", "tag": "细节 01", "title": "密封盖口与桶内粮粒",
                 "desc": "俯拍桶口，密封盖边缘扣得严实，两侧提手一拎就走。",
                 "bullets": ["桶口密封圈可整体取下清洗", "两侧内凹提手，装满也抬得动", "桶身厚实，叠放两个不变形"]},
                {"img": "images/story/p19-scene.jpg", "tag": "场景 02", "title": "储物架上的储粮角落",
                 "desc": "储物间的木架上放着一桶猫粮，旁边备着粮袋和干燥剂。",
                 "bullets": ["适合潮湿地区长期存粮", "半袋口粮倒进来，加两包干燥剂即可", "方形桶身整齐好收纳"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-19"), ("材质", "食品级 PP"), ("颜色", "灰色"),
                      ("桶型", "方形可叠放"), ("密封", "盖口密封圈"), ("提手", "两侧一体提手"), ("清洁方式", "水洗")],
            "box": ["密封储粮桶 ×1", "桶盖密封圈 ×1", "使用说明 ×1"],
            "faq": [
                {"q": "能装多少粮？", "a": "方形桶身容量充足，半袋猫粮倒进去还剩不少空间放干燥剂。"},
                {"q": "能叠放吗？", "a": "可以。方形桶身顶部有卡位，两个叠放也稳。"},
                {"q": "怎么清洗？", "a": "密封圈和桶身都可拆下水洗，擦干后再装回即可。"},
            ],
            "scene_tags": ["潮湿地区", "长期存粮", "储物间", "多宠囤粮"],
            "alts": {"scene": "储物间木架上的灰色密封储粮桶，桶内装着半桶猫粮，旁边有粮袋和干燥剂", "detail": "储粮桶俯拍：桶口密封盖、提手与桶内猫粮颗粒特写"},
        },
        "en": {
            "eyebrow": "Airtight storage · Stackable food bin",
            "tagline": "Humidity stays out, cupboard smells stay away",
            "summary": "A square grey sealed storage bin whose lid ring keeps moisture out; add desiccant packs and kibble stays fresh even longer. Side handles make it easy to lift, and two bins stack to save cabinet space.",
            "stats": [("Airtight", "Moisture lock"), ("Stackable", "Saves cabinet space"), ("Handles", "Easy to carry")],
            "highlights": [
                {"icon": "seal", "title": "Sealed against damp", "desc": "Lid ring snaps shut against cupboard moisture and odors."},
                {"icon": "drop", "title": "Desiccant ready", "desc": "Toss in desiccant packs—still crisp after a week in humid climates."},
                {"icon": "layers", "title": "Stackable", "desc": "Square body stacks two high to save storage space."},
                {"icon": "box", "title": "See the fill level", "desc": "Open the lid and you know how much is left."},
            ],
            "showcase": [
                {"img": "images/story/p19-detail.jpg", "tag": "Detail 01", "title": "Sealed rim and kibble inside",
                 "desc": "From above, the lid edge seals tight, with recessed handles on both sides for lifting.",
                 "bullets": ["Lid gasket lifts out completely for washing", "Recessed side handles make a full bin liftable", "Thick walls keep their shape when stacked"]},
                {"img": "images/story/p19-scene.jpg", "tag": "Scene 02", "title": "A kibble corner on the storage shelf",
                 "desc": "Half a bin of cat kibble on the pantry shelf, with a food bag and desiccant beside it.",
                 "bullets": ["Good for long-term storage in humid regions", "Pour in half a bag and add two desiccant packs", "Square footprint tidies up neatly"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-19"), ("Material", "Food-grade PP"), ("Color", "Grey"),
                      ("Shape", "Square, stackable"), ("Seal", "Lid gasket ring"), ("Handles", "Integrated side handles"), ("Cleaning", "Rinse with water")],
            "box": ["Sealed storage bin ×1", "Lid gasket ring ×1", "User guide ×1"],
            "faq": [
                {"q": "How much food does it hold?", "a": "The square body is roomy: half a bag of kibble goes in with plenty of room for desiccant packs."},
                {"q": "Can it be stacked?", "a": "Yes. The square lid has a seating lip so two bins stack securely."},
                {"q": "How do I clean it?", "a": "Both gasket and bin come apart for rinsing—dry thoroughly before reassembling."},
            ],
            "scene_tags": ["Humid climates", "Long-term storage", "Pantry", "Multi-pet stock-ups"],
            "alts": {"scene": "A grey sealed storage bin with half a bin of kibble on a pantry shelf beside a food bag and desiccant", "detail": "Top-down close-up of the bin's sealed lid, handles and kibble inside"},
        },
    },

    # ------------------------------------------------------------------ 20 清洁刷与量勺套装
    20: {
        "zh": {
            "eyebrow": "拆洗三件套 · 细长刷头",
            "tagline": "伸进出粮口，缝隙里的残渣都刷得出来",
            "summary": "专用清洁刷配细长刷头，正好伸进喂食器出粮口，缝隙里的残渣和小油垢都能刷出来；再加量勺和浅碗，拆洗喂食器一套工具就够。",
            "stats": [("细长刷头", "深入出粮口"), ("3 件套", "刷 + 勺 + 浅碗"), ("可挂", "悬挂收纳")],
            "highlights": [
                {"icon": "brush", "title": "细长刷头", "desc": "刷头细长，出粮口与缝隙都能刷到。"},
                {"icon": "scoop", "title": "量勺兼刮勺", "desc": "取粮量勺还能当刮勺，清理粮仓壁。"},
                {"icon": "bowl", "title": "配套浅碗", "desc": "拆下的零件放浅碗里泡洗，不撒落。"},
                {"icon": "clean", "title": "可挂收纳", "desc": "手柄带挂孔，用完挂起来不占地方。"},
            ],
            "showcase": [
                {"img": "images/story/p20-detail.jpg", "tag": "细节 01", "title": "细长刷头与刷毛",
                 "desc": "刷毛密实有弹性，细长柄身能伸进出粮通道深处。",
                 "bullets": ["刷毛软硬适中，不刮伤机身内壁", "长柄伸进粮仓死角也能刷到", "量勺与小碗可一起收纳"]},
                {"img": "images/story/p20-scene.jpg", "tag": "场景 02", "title": "水槽旁的拆洗现场",
                 "desc": "拆下的粮仓放在大理石台面上，刷子还带着水珠，三件套一起上手。",
                 "bullets": ["拆洗喂食器全套工具一次到位", "刷毛耐水，冲洗后晾干即可", "浅碗可接水泡洗小零件"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-20"), ("套装内容", "清洁刷 + 量勺 + 浅碗"), ("刷头", "细长软毛"),
                      ("材质", "食品级 PP + 尼龙刷毛"), ("收纳", "手柄挂孔"), ("清洁方式", "水洗"), ("适用对象", "PurrFeeder 系列喂食器")],
            "box": ["清洁刷 ×1", "量勺 ×1", "浅碗 ×1"],
            "faq": [
                {"q": "刷子能伸进出粮口吗？", "a": "刷头细长，正好伸进喂食器出粮口，缝隙里的残渣和小油垢都能刷出来。"},
                {"q": "刷毛会刮伤机身吗？", "a": "刷毛软硬适中，正常刷洗不会刮伤机身内壁。"},
                {"q": "只有喂食器能用吗？", "a": "水碗、储粮桶等配件也可以一起刷洗。"},
            ],
            "scene_tags": ["日常清洁", "拆洗喂食器", "配件保养", "新机必备"],
            "alts": {"scene": "厨房水槽旁大理石台面上的清洁刷与量勺套装，刷子带水珠，旁边是拆下的喂食器粮仓", "detail": "清洁刷细长刷头、刷毛与量勺浅碗特写"},
        },
        "en": {
            "eyebrow": "Three-piece wash kit · Slim brush head",
            "tagline": "Reach into the outlet and brush out every hidden crumb",
            "summary": "A dedicated cleaning brush with a slim, long head that reaches right into the feeder outlet and clears crumbs and greasy residue from the seams. Add a scoop and a shallow bowl, and one kit covers the whole teardown.",
            "stats": [("Slim head", "Reaches the outlet"), ("3 pieces", "Brush + scoop + dish"), ("Hangable", "Easy storage")],
            "highlights": [
                {"icon": "brush", "title": "Slim brush head", "desc": "Long, narrow head gets into the outlet and tight seams."},
                {"icon": "scoop", "title": "Scoop doubles as scraper", "desc": "Use the scoop to scrape down the bin walls."},
                {"icon": "bowl", "title": "Matching shallow dish", "desc": "Soak removed parts in the dish without losing bits."},
                {"icon": "clean", "title": "Hang to store", "desc": "Hanging hole in the handle keeps it out of the way."},
            ],
            "showcase": [
                {"img": "images/story/p20-detail.jpg", "tag": "Detail 01", "title": "Slim head and bristles",
                 "desc": "Dense, springy bristles on a long slender handle reach deep into the dispensing channel.",
                 "bullets": ["Medium-soft bristles won't scratch the interior", "Long handle reaches blind corners of the bin", "Scoop and dish store together"]},
                {"img": "images/story/p20-scene.jpg", "tag": "Scene 02", "title": "Teardown by the sink",
                 "desc": "The removed bin sits on the marble counter, brush still beaded with water, all three pieces at work.",
                 "bullets": ["Everything needed to strip and wash the feeder", "Bristles tolerate water—shake dry after rinsing", "The dish holds water for soaking small parts"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-20"), ("Set contents", "Brush + scoop + shallow dish"), ("Brush head", "Slim soft bristles"),
                      ("Material", "Food-grade PP + nylon bristles"), ("Storage", "Hanging hole in handle"), ("Cleaning", "Rinse with water"), ("Fits", "PurrFeeder feeder series")],
            "box": ["Cleaning brush ×1", "Measuring scoop ×1", "Shallow dish ×1"],
            "faq": [
                {"q": "Does the brush fit into the outlet?", "a": "Yes—the slim head reaches right into the outlet and clears crumbs and greasy residue from the seams."},
                {"q": "Will the bristles scratch the body?", "a": "The bristles are medium-soft; normal brushing won't scratch the interior."},
                {"q": "Can it clean other items?", "a": "Water bowls and storage bins are easy to brush clean too."},
            ],
            "scene_tags": ["Routine cleaning", "Feeder teardown", "Accessory care", "New-owner essential"],
            "alts": {"scene": "The cleaning brush and scoop kit on a marble counter by the kitchen sink, brush beaded with water beside a removed feeder bin", "detail": "Close-up of the brush's slim head, bristles and the scoop and shallow dish"},
        },
    },

    # ------------------------------------------------------------------ 21 304 不锈钢食碗
    21: {
        "zh": {
            "eyebrow": "食品级单碗 · 易清洗",
            "tagline": "没有塑料味，湿粮冲一下就干净",
            "summary": "食品级 304 不锈钢单碗，没有塑料味，猫吃完湿粮一冲就干净；碗沿圆润不硌嘴，底部带防滑胶圈，猫拱来拱去也不乱跑。",
            "stats": [("304", "食品级不锈钢"), ("防滑圈", "底部胶圈"), ("圆润", "碗沿不硌嘴")],
            "highlights": [
                {"icon": "bowl", "title": "304 不锈钢内壁", "desc": "食品级拉丝钢材，没有塑料味、不挂油。"},
                {"icon": "cat", "title": "圆润碗沿", "desc": "碗沿圆滑，猫咪胡子碰到也不躲。"},
                {"icon": "clean", "title": "一冲就净", "desc": "湿粮、罐头残渣水冲即净，不易留味。"},
                {"icon": "shield", "title": "防滑胶圈", "desc": "碗底防滑圈，吃饭拱碗也不滑动。"},
            ],
            "showcase": [
                {"img": "images/story/p21-detail.jpg", "tag": "细节 01", "title": "拉丝内壁与圆润碗沿",
                 "desc": "碗沿打磨圆润，内壁拉丝不易挂食，厚实碗身很有分量。",
                 "bullets": ["拉丝内壁，不存油垢不串味", "碗沿圆润不割嘴，舔食更舒服", "碗身厚实，装满粮也稳当"]},
                {"img": "images/story/p21-scene.jpg", "tag": "场景 02", "title": "厨房地板上的橘猫",
                 "desc": "橘猫在厨房地板上低头吃碗里的猫粮，防滑圈让碗稳稳不动。",
                 "bullets": ["干粮、湿粮、饮水都能用", "单碗替换方便，食品级 304 更安心", "猫吃湿粮后水冲即净"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-21"), ("材质", "304 食品级不锈钢"), ("容量", "约 300ml"),
                      ("碗底", "防滑硅胶圈"), ("碗沿", "圆润卷边"), ("清洁方式", "水洗 / 洗碗机"), ("适用宠物", "猫 / 小型犬")],
            "box": ["304 不锈钢食碗 ×1"],
            "faq": [
                {"q": "能替原装碗吗？", "a": "单碗替换很方便，尺寸与 PurrFeeder 单碗位一致。"},
                {"q": "猫会怕胡子碰到碗边吗？", "a": "碗沿圆润不割嘴，猫咪不会因为胡子被碰到而回避吃饭。"},
                {"q": "洗完会有味道吗？", "a": "304 不锈钢不吸味，冲洗后晾干即可，不会残留湿粮味。"},
            ],
            "scene_tags": ["湿粮喂养", "单碗补配", "易清洗", "饮水碗"],
            "alts": {"scene": "厨房浅木色地板上一只橘猫低头吃 PurrFeeder 304 不锈钢食碗里的猫粮", "detail": "304 不锈钢食碗拉丝内壁、圆润碗沿与碗身特写"},
        },
        "en": {
            "eyebrow": "Food-grade single bowl · Easy to wash",
            "tagline": "No plastic taste—wet food rinses right off",
            "summary": "A food-grade 304 stainless steel bowl with no plastic taste: after wet food, one rinse is enough. The rounded rim is gentle on whiskers, and the non-slip ring underneath keeps the bowl put when cats nudge it.",
            "stats": [("304", "Food-grade steel"), ("Anti-slip ring", "Sturdy base"), ("Rounded", "Gentle rim")],
            "highlights": [
                {"icon": "bowl", "title": "304 stainless interior", "desc": "Food-grade brushed steel—no plastic taste, no clinging grease."},
                {"icon": "cat", "title": "Rounded rim", "desc": "Smooth rim so cats don't shy away from whisker contact."},
                {"icon": "clean", "title": "Rinses clean", "desc": "Wet food and can residue rinse off without lingering smell."},
                {"icon": "shield", "title": "Non-slip ring", "desc": "Rubber ring underneath stops the bowl sliding during meals."},
            ],
            "showcase": [
                {"img": "images/story/p21-detail.jpg", "tag": "Detail 01", "title": "Brushed interior and rounded rim",
                 "desc": "The rim is polished smooth, the brushed interior resists grease, and the bowl feels substantial.",
                 "bullets": ["Brushed interior won't hold oil or odors", "Rounded rim doesn't scrape mouths", "Thick body stays steady when full"]},
                {"img": "images/story/p21-scene.jpg", "tag": "Scene 02", "title": "An orange cat on the kitchen floor",
                 "desc": "The orange cat eats from the bowl on the kitchen floor while the non-slip ring keeps it firmly in place.",
                 "bullets": ["Works for dry food, wet food and water", "Easy single-bowl swap in food-grade 304", "Rinses clean after wet food"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-21"), ("Material", "304 food-grade stainless steel"), ("Capacity", "Approx. 300 ml"),
                      ("Base", "Non-slip silicone ring"), ("Rim", "Rounded rolled edge"), ("Cleaning", "Hand wash / dishwasher"), ("For pets", "Cats / small dogs")],
            "box": ["304 stainless bowl ×1"],
            "faq": [
                {"q": "Can it replace the original bowl?", "a": "Yes—single-bowl swap is easy and the size matches PurrFeeder single-bowl seats."},
                {"q": "Will whisker contact bother my cat?", "a": "The rounded rim is gentle and won't scrape—cats won't avoid eating because of whiskers."},
                {"q": "Does it hold smells after washing?", "a": "304 steel doesn't absorb odors; rinse and dry and wet-food smells are gone."},
            ],
            "scene_tags": ["Wet food feeding", "Single-bowl spare", "Easy cleaning", "Water bowl"],
            "alts": {"scene": "An orange cat eating from the PurrFeeder 304 stainless bowl on a light wood kitchen floor", "detail": "Close-up of the 304 bowl's brushed interior, rounded rim and body"},
        },
    },

    # ------------------------------------------------------------------ 22 不锈钢双碗替换装
    22: {
        "zh": {
            "eyebrow": "旧碗换新 · 双碗替换装",
            "tagline": "用了大半年的旧碗有划痕，换上新的严丝合缝",
            "summary": "双碗替换装，尺寸和原装一模一样，卡扣一按就装好；旧碗有划痕、老化或想换新时直接替换，两只狗轮流吃也不串味。",
            "stats": [("原位替换", "卡扣一按即装"), ("双碗 ×2", "严丝合缝"), ("304", "不锈钢内壁")],
            "highlights": [
                {"icon": "bowl", "title": "原装尺寸", "desc": "与出厂双碗尺寸一致，卡扣一按就装好。"},
                {"icon": "clean", "title": "不串味", "desc": "两只狗轮流吃，冲洗后不残留上一只的味道。"},
                {"icon": "shield", "title": "厚实碗沿", "desc": "加厚金属碗沿，长期使用不易磕碰变形。"},
                {"icon": "layers", "title": "双碗成套", "desc": "一次换两只，颜色、光泽完全一致。"},
            ],
            "showcase": [
                {"img": "images/story/p22-detail.jpg", "tag": "细节 01", "title": "碗底卡扣与厚实碗沿",
                 "desc": "碗底卡扣结构与原装位对齐，厚实金属碗沿手感扎实。",
                 "bullets": ["卡扣对准按压即可装好，不松动", "拉丝内壁，不挂油不存味", "厚实碗沿，狗狗舔食不硌嘴"]},
                {"img": "images/story/p22-scene.jpg", "tag": "场景 02", "title": "厨房台面上的双碗换新",
                 "desc": "拆下旧碗的喂食器旁，两只新碗并排摆好，两只猫已经在等饭。",
                 "bullets": ["旧碗出现划痕、发乌时及时换新更卫生", "替换装与原装尺寸一模一样", "两只碗分开冲洗，轮流用不串味"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-22"), ("材质", "304 食品级不锈钢"), ("配置", "双碗替换装 ×2"),
                      ("安装方式", "碗底卡扣原位替换"), ("适配机型", "PurrFeeder 双碗款主机"), ("清洁方式", "水洗 / 洗碗机"), ("适用宠物", "猫 / 犬")],
            "box": ["304 不锈钢食碗 ×2", "安装说明 ×1"],
            "faq": [
                {"q": "和双碗配件有什么区别？", "a": "双碗配件带托盘，用于升级分碗；替换装只有两只碗，专门换掉旧碗。"},
                {"q": "装上会不会松？", "a": "尺寸与原装一致，卡扣一按即装好，严丝合缝。"},
                {"q": "多久换一次？", "a": "碗面出现明显划痕或发乌时换新，一般用大半年后考虑更换即可。"},
            ],
            "scene_tags": ["替换装", "旧碗换新", "双犬家庭", "日常耗材"],
            "alts": {"scene": "厨房台面上两只替换新碗并排放着，旁边是拆下旧碗的深青色喂食器和两只猫", "detail": "不锈钢双碗替换装碗底卡扣与厚实碗沿特写"},
        },
        "en": {
            "eyebrow": "Fresh bowls · Twin-bowl replacement set",
            "tagline": "When old bowls get scratched, new ones fit like the day you bought it",
            "summary": "A twin-bowl replacement set sized exactly like the originals—clips click straight in. When the old bowls are scratched, worn or you simply want fresh ones, swap them in; two dogs sharing turns won't taste the previous meal.",
            "stats": [("Direct swap", "Clips click in"), ("Twin bowls ×2", "Exact fit"), ("304", "Stainless interior")],
            "highlights": [
                {"icon": "bowl", "title": "Original dimensions", "desc": "Same size as factory bowls—clips seat with one press."},
                {"icon": "clean", "title": "No lingering smells", "desc": "Two dogs take turns without the previous meal carrying over."},
                {"icon": "shield", "title": "Thick rim", "desc": "Reinforced steel rim resists dents and deformation over time."},
                {"icon": "layers", "title": "Matched pair", "desc": "Both bowls replaced at once—same finish and shine."},
            ],
            "showcase": [
                {"img": "images/story/p22-detail.jpg", "tag": "Detail 01", "title": "Base clips and thick rims",
                 "desc": "The base clips line up with the original seats, and the heavy steel rim feels solid.",
                 "bullets": ["Line up the clips, press to seat—no wobble", "Brushed interior won't hold oil or odors", "Thick rim is gentle on tongues"]},
                {"img": "images/story/p22-scene.jpg", "tag": "Scene 02", "title": "New bowls on the kitchen counter",
                 "desc": "Beside the feeder with its old bowls removed, the new pair rests ready while two cats wait for dinner.",
                 "bullets": ["Refresh bowls when they're scratched or dull—more hygienic", "Replacement set matches the originals exactly", "Wash separately and rotate without flavor carryover"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-22"), ("Material", "304 food-grade stainless steel"), ("Set", "Twin bowls ×2"),
                      ("Installation", "Clip-in base swap"), ("Fits", "PurrFeeder twin-bowl feeders"), ("Cleaning", "Hand wash / dishwasher"), ("For pets", "Cats / dogs")],
            "box": ["304 stainless bowls ×2", "Installation sheet ×1"],
            "faq": [
                {"q": "How is this different from the twin-bowl accessory?", "a": "The accessory includes a tray for upgrading to split feeding; the replacement set is just the two bowls for swapping out old ones."},
                {"q": "Will it sit loosely?", "a": "It matches the original dimensions—press the clips and it seats flush."},
                {"q": "How often should I replace them?", "a": "Once the surface shows heavy scratches or dulls—usually after half a year or so of daily use."},
            ],
            "scene_tags": ["Replacement set", "Bowl refresh", "Two-dog homes", "Everyday consumable"],
            "alts": {"scene": "A replacement pair of bowls on a kitchen counter beside a deep-teal feeder without bowls and two cats", "detail": "Close-up of the twin replacement bowls' base clips and thick rims"},
        },
    },

    # ------------------------------------------------------------------ 23 陶瓷碗替换装
    23: {
        "zh": {
            "eyebrow": "陶瓷替换装 · 重身更稳",
            "tagline": "比塑料碗沉，狗狗拱来拱去也推不动",
            "summary": "陶瓷食盆替换装，比塑料碗重得多，狗狗吃饭拱来拱去碗也不会满屋跑；釉面光滑好清洗，家里摔了一个正好买来配对。",
            "stats": [("陶瓷", "厚重稳当"), ("釉面", "光滑易洗"), ("替换装", "配对省心")],
            "highlights": [
                {"icon": "bowl", "title": "陶瓷重身", "desc": "比塑料碗重，狗拱来拱去碗也不乱跑。"},
                {"icon": "clean", "title": "光滑釉面", "desc": "釉面不挂油，冲洗后光洁如新。"},
                {"icon": "layers", "title": "原装配对", "desc": "替换装与原装陶瓷碗同款，摔坏一只也能配回一对。"},
                {"icon": "shield", "title": "厚实碗身", "desc": "厚实陶瓷碗壁，日常磕碰更抗造。"},
            ],
            "showcase": [
                {"img": "images/story/p23-detail.jpg", "tag": "细节 01", "title": "釉面与圆润碗沿",
                 "desc": "奶白色釉面温润光滑，圆润碗沿与厚实碗身手感扎实。",
                 "bullets": ["釉面光滑，不挂油不串味", "圆润碗沿，狗狗舔食不硌嘴", "碗壁加厚，日常磕碰不易崩边"]},
                {"img": "images/story/p23-scene.jpg", "tag": "场景 02", "title": "浅木地板上的新碗",
                 "desc": "奶白色陶瓷碗放在浅木地板上，小型犬低头吃得正香。",
                 "bullets": ["摔坏一只也能买替换装重新配对", "陶瓷重量稳，狗狗拱碗不移动", "适合干粮、湿粮与饮水"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-23"), ("材质", "食品级陶瓷"), ("颜色", "奶白色"),
                      ("配置", "陶瓷碗替换装 ×1"), ("设计", "厚实釉面碗身"), ("清洁方式", "水洗 / 洗碗机"), ("适用宠物", "猫 / 犬")],
            "box": ["陶瓷食碗 ×1", "使用说明 ×1"],
            "faq": [
                {"q": "和原来的陶瓷碗一样吗？", "a": "替换装按原装陶瓷碗同款制作，买回来就能配对使用。"},
                {"q": "容易摔碎吗？", "a": "陶瓷碗壁加厚，日常使用不易碎，但陶瓷材质仍建议避免高处跌落。"},
                {"q": "能放洗碗机吗？", "a": "可以，釉面陶瓷支持洗碗机清洗。"},
            ],
            "scene_tags": ["陶瓷替换", "配对补买", "爱拱碗的狗", "湿粮喂养"],
            "alts": {"scene": "浅木色地板上奶白色陶瓷宠物碗，小型犬在碗边吃狗粮", "detail": "陶瓷碗光滑釉面、圆润碗沿与厚实碗身特写"},
        },
        "en": {
            "eyebrow": "Ceramic replacement · Heavier and steadier",
            "tagline": "Heftier than plastic—won't budge while your dog roots around",
            "summary": "A ceramic bowl replacement that weighs far more than plastic, so it stays put instead of skidding across the floor. The smooth glaze washes clean, and if one bowl broke, this is the exact match for a pair again.",
            "stats": [("Ceramic", "Heavy and steady"), ("Glazed", "Smooth, easy to wash"), ("Replacement", "Pairs up again")],
            "highlights": [
                {"icon": "bowl", "title": "Heavy ceramic body", "desc": "Heavier than plastic so it doesn't wander when dogs root around."},
                {"icon": "clean", "title": "Smooth glaze", "desc": "Glaze resists grease—rinses back to looking new."},
                {"icon": "layers", "title": "Matches the original", "desc": "Same model as the stock ceramic bowl—replace one and pair them again."},
                {"icon": "shield", "title": "Thick walls", "desc": "Reinforced ceramic walls handle everyday knocks."},
            ],
            "showcase": [
                {"img": "images/story/p23-detail.jpg", "tag": "Detail 01", "title": "Glaze and rounded rim",
                 "desc": "A warm cream glaze, rounded rim and thick body that feels substantial in hand.",
                 "bullets": ["Smooth glaze won't hold oil or pick up smells", "Rounded rim is comfortable on tongues", "Thickened walls resist chipping in daily use"]},
                {"img": "images/story/p23-scene.jpg", "tag": "Scene 02", "title": "A new bowl on the light wood floor",
                 "desc": "The cream ceramic bowl sits on the light wood floor while a small dog eats happily.",
                 "bullets": ["Replace one broken bowl and get a matching pair again", "Ceramic weight keeps the bowl in place", "Works for dry food, wet food and water"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-23"), ("Material", "Food-grade ceramic"), ("Color", "Cream white"),
                      ("Set", "Ceramic bowl replacement ×1"), ("Design", "Thick glazed body"), ("Cleaning", "Hand wash / dishwasher"), ("For pets", "Cats / dogs")],
            "box": ["Ceramic bowl ×1", "User guide ×1"],
            "faq": [
                {"q": "Is it the same as the original ceramic bowl?", "a": "Yes—the replacement is made to match the stock ceramic bowl so it pairs right away."},
                {"q": "Does it break easily?", "a": "Walls are thickened for everyday use, but as with any ceramic, avoid drops from height."},
                {"q": "Is it dishwasher safe?", "a": "Yes, the glazed ceramic is dishwasher friendly."},
            ],
            "scene_tags": ["Ceramic replacement", "Matching pair", "Dogs that push bowls", "Wet food feeding"],
            "alts": {"scene": "A cream ceramic pet bowl on a light wood floor with a small dog eating kibble beside it", "detail": "Close-up of the ceramic bowl's smooth glaze, rounded rim and thick body"},
        },
    },

    # ------------------------------------------------------------------ 24 无谷全价猫粮 2kg
    24: {
        "zh": {
            "eyebrow": "日常口粮 · 适配自动喂食器",
            "tagline": "颗粒大小刚好卡进出粮口，不碎也不起粉",
            "summary": "无谷配方全价猫粮，颗粒大小专为自动喂食器调校：倒进粮仓不卡粮、不碎粒，碗底几乎看不到粉；2kg 一袋正好装满粮仓，肠胃也更安稳。",
            "stats": [("无谷", "全价配方"), ("2kg", "一袋一仓"), ("适配", "自动喂食器")],
            "highlights": [
                {"icon": "leaf", "title": "无谷配方", "desc": "不添加谷物，肠胃敏感的猫也吃得安稳。"},
                {"icon": "scale", "title": "颗粒适配出粮口", "desc": "粒径均匀，落粮顺畅不卡、不碎。"},
                {"icon": "bowl", "title": "少粉少渣", "desc": "颗粒紧实，碗底几乎不起粉。"},
                {"icon": "heart", "title": "全价营养", "desc": "成猫日常所需营养一袋搞定。"},
            ],
            "showcase": [
                {"img": "images/story/p24-detail.jpg", "tag": "细节 01", "title": "颗粒的酥脆与烘焙色泽",
                 "desc": "微距下颗粒形状饱满、深浅均匀，咬开是酥脆的断面。",
                 "bullets": ["颗粒大小统一，适配自动喂食器螺旋出粮", "烘焙色泽均匀，不焦不生", "颗粒紧实，运输不易碎"]},
                {"img": "images/story/p24-scene.jpg", "tag": "场景 02", "title": "喂食器出粮口旁的饭碗",
                 "desc": "猫在食碗前埋头吃粮，身后就是深青色喂食器的出粮口。",
                 "bullets": ["2kg 一袋正好装满 3L 左右的粮仓", "换粮时按 7 天比例过渡更稳妥", "搭配喂食器定时定量，不剩粮不返潮"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-24"), ("净含量", "2kg"), ("适用宠物", "成猫"),
                      ("配方", "无谷全价"), ("颗粒形态", "均匀中空圆粒"), ("适用喂食器", "PurrFeeder 自动喂食器全系"), ("保质期", "18 个月")],
            "box": ["无谷全价猫粮 2kg ×1", "封口夹 ×1"],
            "faq": [
                {"q": "会卡在喂食器里吗？", "a": "颗粒大小按喂食器出粮口调校，下单前确认出粮口规格即可，正常使用不卡粮。"},
                {"q": "换粮需要注意什么？", "a": "建议用 7 天时间从旧粮逐步过渡，每天增加新粮比例。"},
                {"q": "一袋能吃多久？", "a": "按一只 4kg 成猫的食量，2kg 大约可以吃一个月左右。"},
            ],
            "scene_tags": ["日常口粮", "自动喂食器搭配", "肠胃敏感", "成猫"],
            "alts": {"scene": "猫在厨房台面上的食碗前吃 PurrFeeder 无谷猫粮，旁边是深青色喂食器出粮口", "detail": "无谷猫粮颗粒的微距特写，酥脆质感与均匀烘焙色"},
        },
        "en": {
            "eyebrow": "Daily kibble · Tuned for automatic feeders",
            "tagline": "Kibble sized to the outlet—no jams, no crumbs, no dust",
            "summary": "A grain-free complete cat food whose kibble size is tuned for automatic feeders: it pours through the bin without jamming or breaking, and leaves almost no dust at the bottom of the bowl. One 2 kg bag fills the bin neatly and sits easy on sensitive stomachs.",
            "stats": [("Grain-free", "Complete formula"), ("2 kg", "One bag per bin"), ("Feeder-ready", "Kibble size fits")],
            "highlights": [
                {"icon": "leaf", "title": "Grain-free formula", "desc": "No added grains—gentler for cats with sensitive digestion."},
                {"icon": "scale", "title": "Sized for the outlet", "desc": "Uniform kibble drops smoothly without jams or breaking."},
                {"icon": "bowl", "title": "Barely any dust", "desc": "Dense kibble leaves almost no powder at the bowl bottom."},
                {"icon": "heart", "title": "Complete nutrition", "desc": "Everything an adult cat needs in one bag."},
            ],
            "showcase": [
                {"img": "images/story/p24-detail.jpg", "tag": "Detail 01", "title": "Crunchy kibble, even bake",
                 "desc": "Up close, the kibble is plump and evenly colored with a crisp break.",
                 "bullets": ["Uniform size works with the feeder's auger", "Even bake—never burnt or underdone", "Dense kibble travels without crumbling"]},
                {"img": "images/story/p24-scene.jpg", "tag": "Scene 02", "title": "The bowl beside the feeder's outlet",
                 "desc": "The cat dives into its bowl with the deep-teal feeder outlet just behind it.",
                 "bullets": ["One 2 kg bag fills a bin of roughly 3 L", "Transition over 7 days when switching food", "Portioned by the feeder—no leftovers going stale"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-24"), ("Net weight", "2 kg"), ("For pets", "Adult cats"),
                      ("Formula", "Grain-free complete"), ("Kibble", "Uniform round kibble"), ("Feeder fit", "All PurrFeeder automatic feeders"), ("Shelf life", "18 months")],
            "box": ["Grain-free complete cat food 2 kg ×1", "Bag clip ×1"],
            "faq": [
                {"q": "Will it jam the feeder?", "a": "Kibble size is tuned to the outlet; check your feeder outlet spec before ordering—normal use won't jam."},
                {"q": "How should I switch foods?", "a": "Transition over 7 days, increasing the share of new food a little each day."},
                {"q": "How long does a bag last?", "a": "For a 4 kg adult cat, a 2 kg bag lasts about a month."},
            ],
            "scene_tags": ["Daily kibble", "Feeder pairing", "Sensitive stomachs", "Adult cats"],
            "alts": {"scene": "A cat eating PurrFeeder grain-free kibble from a bowl on a kitchen counter beside a deep-teal feeder outlet", "detail": "Macro close-up of grain-free cat kibble with a crisp texture and even bake"},
        },
    },
# ------------------------------------------------------------------ 25 冻干混合狗粮 5kg
    25: {
        "zh": {
            "eyebrow": "冻干混粮 · 5kg 大包装",
            "tagline": "冻干块给足，挑食的萨摩耶也守着饭点",
            "summary": "干粮里混着看得见的大块冻干，适口性直接拉满；冻干和干粮混合均匀，倒进粮仓不结块，5kg 大包装两只狗能吃半个月。",
            "stats": [("5kg", "大包装"), ("冻干+干粮", "双拼配方"), ("不结块", "适配粮仓")],
            "highlights": [
                {"icon": "bone", "title": "冻干混干粮", "desc": "看得见的大块冻干，挑食狗也爱吃。"},
                {"icon": "scale", "title": "混合均匀", "desc": "冻干与干粮比例均匀，每顿都有肉块。"},
                {"icon": "bowl", "title": "倒仓不结块", "desc": "颗粒干爽，倒进粮仓不结团不粘壁。"},
                {"icon": "leaf", "title": "大包装囤粮", "desc": "5kg 大袋，两只狗能吃半个月。"},
            ],
            "showcase": [
                {"img": "images/story/p25-detail.jpg", "tag": "细节 01", "title": "干粮与冻干块的丰富质感",
                 "desc": "微距下干粮颗粒与浅色冻干块混在一起，纹理清晰可见。",
                 "bullets": ["冻干块大且完整，不是碎渣", "干粮颗粒干爽不油腻，不粘粮仓壁", "混合均匀，每顿都能吃到肉块"]},
                {"img": "images/story/p25-scene.jpg", "tag": "场景 02", "title": "金毛的开工饭",
                 "desc": "金毛在明亮厨房地板上大口吃着混了冻干的狗粮，碗里肉块看得清清楚楚。",
                 "bullets": ["适合挑食、需要提升食欲的狗狗", "两只狗家庭 5kg 约吃半个月", "搭配自动喂食器定时出粮，不怕挑食不吃"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-25"), ("净含量", "5kg"), ("适用宠物", "成犬 / 中大型犬"),
                      ("配方", "冻干混合干粮"), ("冻干占比", "约 8%"), ("颗粒形态", "圆形干粮 + 方形冻干块"), ("保质期", "18 个月")],
            "box": ["冻干混合狗粮 5kg ×1", "封口夹 ×1"],
            "faq": [
                {"q": "冻干块多吗？", "a": "冻干占比约 8%，每顿都能看到大块冻干，不是零星碎渣。"},
                {"q": "倒进喂食器会堵吗？", "a": "干粮与冻干块大小适中、干爽不粘连，常规出粮口可以顺畅通过。"},
                {"q": "5kg 能吃多久？", "a": "两只中型犬大约能吃半个月，食量小一些可以吃更久。"},
            ],
            "scene_tags": ["挑食狗狗", "多狗家庭", "中大包装", "提升食欲"],
            "alts": {"scene": "明亮厨房地板上金毛低头吃混着冻干块的 PurrFeeder 狗粮", "detail": "狗粮颗粒与浅色冻干块混合的微距特写"},
        },
        "en": {
            "eyebrow": "Freeze-dried mix · 5 kg bulk bag",
            "tagline": "Generous freeze-dried pieces—even a fussy Samoyed waits for dinner",
            "summary": "Visible chunks of freeze-dried meat mixed into the kibble bring palatability straight up. The mix is evenly distributed so nothing clumps in the bin, and the 5 kg bag keeps two dogs going for half a month.",
            "stats": [("5 kg", "Bulk bag"), ("Freeze-dried + kibble", "Dual formula"), ("No clumping", "Bin friendly")],
            "highlights": [
                {"icon": "bone", "title": "Freeze-dried & kibble mix", "desc": "Visible chunks of freeze-dried meat even picky eaters love."},
                {"icon": "scale", "title": "Evenly mixed", "desc": "Consistent ratio means meat in every single meal."},
                {"icon": "bowl", "title": "No clumping in the bin", "desc": "Dry, clean pieces pour in without forming clumps or sticking."},
                {"icon": "leaf", "title": "Bulk value", "desc": "A 5 kg bag lasts two dogs half a month."},
            ],
            "showcase": [
                {"img": "images/story/p25-detail.jpg", "tag": "Detail 01", "title": "Kibble and freeze-dried chunks up close",
                 "desc": "Macro view: dry kibble mingled with pale freeze-dried cubes, textures crisp and clear.",
                 "bullets": ["Large intact freeze-dried chunks—not dusty crumbs", "Kibble is dry, not greasy, so it won't stick to bin walls", "Even mixing means meat in every meal"]},
                {"img": "images/story/p25-scene.jpg", "tag": "Scene 02", "title": "The Golden's big meal",
                 "desc": "The Golden Retriever digs in on a bright kitchen floor, meat chunks clearly visible in the bowl.",
                 "bullets": ["Great for picky eaters who need their appetite lifted", "A 5 kg bag lasts about half a month for two dogs", "Timed portions from the feeder keep fussy dogs on schedule"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-25"), ("Net weight", "5 kg"), ("For pets", "Adult / medium & large dogs"),
                      ("Formula", "Freeze-dried mixed with kibble"), ("Freeze-dried share", "About 8%"), ("Pieces", "Round kibble + square freeze-dried cubes"), ("Shelf life", "18 months")],
            "box": ["Freeze-dried mixed dog food 5 kg ×1", "Bag clip ×1"],
            "faq": [
                {"q": "Are there plenty of freeze-dried pieces?", "a": "About 8% freeze-dried—large chunks you can see in every meal, not just scattered crumbs."},
                {"q": "Will it clog the feeder?", "a": "The kibble and chunks are moderate in size and stay dry, so standard outlets pass them smoothly."},
                {"q": "How long does 5 kg last?", "a": "Roughly half a month for two medium dogs, longer for lighter appetites."},
            ],
            "scene_tags": ["Picky eaters", "Multi-dog homes", "Bulk bag", "Appetite boost"],
            "alts": {"scene": "A Golden Retriever eating PurrFeeder dog food mixed with freeze-dried pieces on a bright kitchen floor", "detail": "Macro close-up of dog kibble mixed with pale freeze-dried meat cubes"},
        },
    },

    # ------------------------------------------------------------------ 26 幼猫营养粮 1.5kg
    26: {
        "zh": {
            "eyebrow": "幼猫成长配方 · 小颗粒",
            "tagline": "刚断奶的小奶猫，也咬得动的小颗粒",
            "summary": "幼猫成长配方，把颗粒做小做圆，两个多月的小猫一口就能咬碎；营养均衡，便便成型，1.5kg 刚好陪小猫度过断奶后的第一个月。",
            "stats": [("小颗粒", "易咀嚼"), ("1.5kg", "幼猫首月量"), ("成猫过渡", "可泡软")],
            "highlights": [
                {"icon": "heart", "title": "幼猫成长配方", "desc": "针对断奶后幼猫的营养需求配比。"},
                {"icon": "scale", "title": "细小圆颗粒", "desc": "颗粒小又圆，小乳牙也咬得动。"},
                {"icon": "bowl", "title": "助力成型", "desc": "配方温和，幼猫便便更成型。"},
                {"icon": "leaf", "title": "可用温水泡软", "desc": "刚断奶的小猫可用温水泡软后喂。"},
            ],
            "showcase": [
                {"img": "images/story/p26-detail.jpg", "tag": "细节 01", "title": "小颗粒的细腻表面",
                 "desc": "微距看颗粒细小圆润，表面细腻、色泽均匀。",
                 "bullets": ["颗粒直径明显小于成猫粮，幼猫好咬", "色泽均匀，少见碎粒与粉末", "颗粒表面细腻，温水易泡开"]},
                {"img": "images/story/p26-scene.jpg", "tag": "场景 02", "title": "毛毯窗边的小奶猫",
                 "desc": "晨光里的毛毯上，小奶猫低头吃着碗里的幼猫粮。",
                 "bullets": ["适合 2–12 月龄幼猫", "断奶初期可用温水泡软 5–10 分钟", "可搭配小份量定时出粮"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-26"), ("净含量", "1.5kg"), ("适用宠物", "2–12 月龄幼猫"),
                      ("配方", "幼猫营养配方"), ("颗粒形态", "细小圆颗粒"), ("喂养建议", "温水可泡软"), ("保质期", "18 个月")],
            "box": ["幼猫营养粮 1.5kg ×1", "封口夹 ×1"],
            "faq": [
                {"q": "多大的猫可以吃？", "a": "适合 2 月龄以上、刚开始吃干粮的幼猫，刚断奶时可用温水泡软。"},
                {"q": "泡软要多久？", "a": "温水泡 5–10 分钟即可，建议现泡现喂。"},
                {"q": "能和喂食器一起用吗？", "a": "颗粒小，可搭配喂食器的小份量模式定时喂。"},
            ],
            "scene_tags": ["断奶幼猫", "2–12 月龄", "小颗粒", "窗边喂食"],
            "alts": {"scene": "窗边柔软毛毯上一只小奶猫低头吃碗里的 PurrFeeder 幼猫粮", "detail": "细小圆润的幼猫粮颗粒微距特写"},
        },
        "en": {
            "eyebrow": "Kitten growth formula · Tiny kibble",
            "tagline": "Tiny kibble even a newly weaned kitten can chew",
            "summary": "The kitten formula shrinks the kibble into small, round pieces a two-month-old can crunch in one bite. Balanced nutrition keeps stools formed, and the 1.5 kg bag covers the first month after weaning.",
            "stats": [("Tiny kibble", "Easy to chew"), ("1.5 kg", "First-month supply"), ("Soakable", "For weaning")],
            "highlights": [
                {"icon": "heart", "title": "Kitten growth formula", "desc": "Proportioned for post-weaning kittens' nutritional needs."},
                {"icon": "scale", "title": "Tiny round kibble", "desc": "Small and round—little milk teeth can manage it."},
                {"icon": "bowl", "title": "Firmer stools", "desc": "A gentle formula that helps keep kitten stools formed."},
                {"icon": "leaf", "title": "Soak in warm water", "desc": "Newly weaned kittens can have it softened first."},
            ],
            "showcase": [
                {"img": "images/story/p26-detail.jpg", "tag": "Detail 01", "title": "Fine surface, tiny pieces",
                 "desc": "Up close the kibble is small and round, with a fine even surface and consistent color.",
                 "bullets": ["Clearly smaller than adult kibble—kittens can chew it", "Even color with few broken pieces or dust", "Fine surface softens quickly in warm water"]},
                {"img": "images/story/p26-scene.jpg", "tag": "Scene 02", "title": "A kitten on a blanket by the window",
                 "desc": "In soft morning light, a kitten eats its kitten kibble from a bowl on the blanket.",
                 "bullets": ["For kittens aged 2–12 months", "Soak 5–10 minutes in warm water during early weaning", "Pairs with small timed portions from the feeder"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-26"), ("Net weight", "1.5 kg"), ("For pets", "Kittens 2–12 months"),
                      ("Formula", "Kitten nutrition"), ("Kibble", "Tiny round pieces"), ("Feeding tip", "Can be soaked in warm water"), ("Shelf life", "18 months")],
            "box": ["Kitten nutrition food 1.5 kg ×1", "Bag clip ×1"],
            "faq": [
                {"q": "From what age can kittens eat it?", "a": "For kittens from 2 months old starting dry food; soften with warm water right after weaning."},
                {"q": "How long to soak?", "a": "5–10 minutes in warm water; soak fresh each time."},
                {"q": "Does it work with the feeder?", "a": "The kibble is small, so it works with the feeder's small-portion mode."},
            ],
            "scene_tags": ["Weaning kittens", "2–12 months", "Tiny kibble", "Window-side feeding"],
            "alts": {"scene": "A kitten eating PurrFeeder kitten kibble from a bowl on a soft blanket by the window", "detail": "Macro close-up of tiny round kitten kibble"},
        },
    },

    # ------------------------------------------------------------------ 27 成犬低敏粮 3kg
    27: {
        "zh": {
            "eyebrow": "成犬低敏配方 · 三文鱼 + 米",
            "tagline": "一换粮就软便的肠胃，换它两周就安稳",
            "summary": "低敏配方减少常见过敏原，用三文鱼与米作为主要蛋白和碳水来源，配料表干净；肠胃敏感的柯基、拉布拉多换粮两周后肚子就稳定下来。",
            "stats": [("低敏", "减少过敏原"), ("三文鱼", "优质蛋白"), ("3kg", "适中包装")],
            "highlights": [
                {"icon": "shield", "title": "低敏配方", "desc": "减少常见过敏原，肠胃敏感狗狗更安心。"},
                {"icon": "leaf", "title": "三文鱼 + 米", "desc": "优质蛋白与易消化碳水搭配。"},
                {"icon": "sparkle", "title": "配料表干净", "desc": "不添加乱七八糟的东西，减少过敏风险。"},
                {"icon": "heart", "title": "皮肤毛发友好", "desc": "三文鱼提供不饱和脂肪酸，毛发更亮。"},
            ],
            "showcase": [
                {"img": "images/story/p27-detail.jpg", "tag": "细节 01", "title": "细腻颗粒与三文鱼米粒示意",
                 "desc": "颗粒细腻紧实，旁边配少量三文鱼与米粒，代表低敏配方来源。",
                 "bullets": ["颗粒细腻均匀，好消化", "三文鱼提供优质蛋白与不饱和脂肪酸", "米为易消化碳水来源"]},
                {"img": "images/story/p27-scene.jpg", "tag": "场景 02", "title": "厨房木地板上的拉布拉多",
                 "desc": "拉布拉多站在明亮厨房的木地板上，低头慢慢吃低敏粮。",
                 "bullets": ["适合一换粮就软便、挠痒的敏感犬", "建议用 7–10 天与旧粮过渡", "3kg 一袋中型犬约吃两到三周"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-27"), ("净含量", "3kg"), ("适用宠物", "成犬"),
                      ("配方", "低敏配方"), ("主要原料", "三文鱼、大米"), ("颗粒形态", "细腻圆粒"), ("保质期", "18 个月")],
            "box": ["成犬低敏粮 3kg ×1", "封口夹 ×1"],
            "faq": [
                {"q": "低敏是什么意思？", "a": "配方去掉了谷物、牛肉等常见过敏原，改用三文鱼和米，更适合肠胃或皮肤敏感的狗。"},
                {"q": "换粮会拉肚子吗？", "a": "建议用 7–10 天按比例从旧粮过渡，给肠胃适应时间。"},
                {"q": "柯基能吃吗？", "a": "可以。柯基、拉布拉多这类容易肠胃敏感的犬种都可以按体重定量喂。"},
            ],
            "scene_tags": ["肠胃敏感", "换粮软便", "易过敏犬种", "成犬"],
            "alts": {"scene": "明亮厨房木地板上拉布拉多低头吃 PurrFeeder 成犬低敏粮", "detail": "成犬低敏粮颗粒细腻质感，配少量三文鱼与米粒的微距特写"},
        },
        "en": {
            "eyebrow": "Adult dog hypoallergenic · Salmon + rice",
            "tagline": "For guts that react to every new food—steady within two weeks",
            "summary": "The hypoallergenic formula cuts out common allergens and uses salmon and rice as its main protein and carb sources, with a clean ingredient list. Corgis and Labradors with sensitive stomachs settle down about two weeks after switching.",
            "stats": [("Hypoallergenic", "Fewer allergens"), ("Salmon", "Quality protein"), ("3 kg", "Right-sized bag")],
            "highlights": [
                {"icon": "shield", "title": "Hypoallergenic formula", "desc": "Fewer common allergens for sensitive dogs."},
                {"icon": "leaf", "title": "Salmon + rice", "desc": "Quality protein paired with easy-to-digest carbs."},
                {"icon": "sparkle", "title": "Clean ingredient list", "desc": "Nothing unnecessary added, lowering allergy risk."},
                {"icon": "heart", "title": "Skin and coat friendly", "desc": "Salmon supplies omega fatty acids for a shinier coat."},
            ],
            "showcase": [
                {"img": "images/story/p27-detail.jpg", "tag": "Detail 01", "title": "Fine kibble with salmon and rice cues",
                 "desc": "Fine, dense kibble alongside a little salmon and rice as a visual nod to the hypoallergenic sources.",
                 "bullets": ["Fine, even kibble that's easy to digest", "Salmon brings quality protein and omega fatty acids", "Rice is an easy-to-digest carb source"]},
                {"img": "images/story/p27-scene.jpg", "tag": "Scene 02", "title": "A Labrador on the kitchen wood floor",
                 "desc": "The Labrador stands on the bright kitchen floor, eating its hypoallergenic food slowly.",
                 "bullets": ["For sensitive dogs that get loose stools or itch on new food", "Transition over 7–10 days with the old food", "A 3 kg bag lasts a medium dog two to three weeks"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-27"), ("Net weight", "3 kg"), ("For pets", "Adult dogs"),
                      ("Formula", "Hypoallergenic"), ("Main ingredients", "Salmon, rice"), ("Kibble", "Fine round pieces"), ("Shelf life", "18 months")],
            "box": ["Adult dog hypoallergenic food 3 kg ×1", "Bag clip ×1"],
            "faq": [
                {"q": "What does hypoallergenic mean here?", "a": "Common allergens like grains and beef are left out in favor of salmon and rice—better for sensitive digestion or skin."},
                {"q": "Will switching cause loose stools?", "a": "Transition over 7–10 days, mixing gradually with the old food to give the gut time to adjust."},
                {"q": "Can Corgis eat it?", "a": "Yes—Corgis, Labradors and other sensitive breeds can eat it, portioned by weight."},
            ],
            "scene_tags": ["Sensitive stomachs", "Reactions to new food", "Allergy-prone breeds", "Adult dogs"],
            "alts": {"scene": "A Labrador eating PurrFeeder adult hypoallergenic food on a bright kitchen wood floor", "detail": "Macro close-up of fine hypoallergenic kibble with a little salmon and rice"},
        },
    },

    # ------------------------------------------------------------------ 28 猫零食冻干 500g
    28: {
        "zh": {
            "eyebrow": "纯肉冻干 · 训练奖励",
            "tagline": "掰开能看到肉丝，挑食的那只也埋头吃光",
            "summary": "纯肉冻干零食，浅米色与淡粉色相间的肉粒掰开能看到清晰肉质纤维；当训练奖励，或捏碎撒在猫粮上，挑食的猫立刻埋头吃光。",
            "stats": [("纯肉", "单一肉源"), ("500g", "大袋耐吃"), ("百搭", "奖励 / 拌粮")],
            "highlights": [
                {"icon": "heart", "title": "纯肉冻干", "desc": "掰开可见清晰肉质纤维，不是碎渣压块。"},
                {"icon": "sparkle", "title": "训练奖励神器", "desc": "小块好拿，两只猫学握手都飞快。"},
                {"icon": "bowl", "title": "拌粮增味", "desc": "捏碎撒在猫粮上，挑食猫立刻开吃。"},
                {"icon": "box", "title": "500g 大袋", "desc": "一大袋能吃很久，性价比高。"},
            ],
            "showcase": [
                {"img": "images/story/p28-detail.jpg", "tag": "细节 01", "title": "冻干肉粒的肉质纤维",
                 "desc": "浅米色与淡粉色相间的冻干小块，断面能看到一丝丝的肉纤维。",
                 "bullets": ["整块冻干，不是碎肉压成的颗粒", "浅米色与淡粉色相间，肉质纹理清晰", "小块设计，训练时一口一块不噎"]},
                {"img": "images/story/p28-scene.jpg", "tag": "场景 02", "title": "茶几上的下午茶",
                 "desc": "猫趴在客厅茶几旁，碗里一半猫粮一半冻干，吃得停不下来。",
                 "bullets": ["训练奖励、拌粮增味、日常零食都能用", "500g 一大袋，每天少量能吃好几个月", "捏碎撒在粮上，挑食的猫也爱吃"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-28"), ("净含量", "500g"), ("适用宠物", "猫"),
                      ("配方", "纯肉冻干"), ("形态", "小块冻干肉粒"), ("喂食方式", "直接喂 / 泡水 / 拌粮"), ("保质期", "18 个月")],
            "box": ["猫零食冻干 500g ×1", "封口夹 ×1"],
            "faq": [
                {"q": "是真肉做的吗？", "a": "纯肉冻干，掰开能看到清晰的肉质纤维，不是碎肉压制的颗粒。"},
                {"q": "每天能喂多少？", "a": "零食占每日总热量的一小部分即可，训练时每次几粒就够了。"},
                {"q": "可以泡水吗？", "a": "可以，温水泡开后猫咪更爱喝水，也可捏碎拌粮。"},
            ],
            "scene_tags": ["训练奖励", "挑食猫咪", "拌粮增味", "日常零食"],
            "alts": {"scene": "客厅木质茶几旁一只猫低头吃碗里混着冻干肉粒的猫零食", "detail": "纯肉冻干小块散落在陶瓷小碟与木质台面上的微距特写，可见肉质纤维"},
        },
        "en": {
            "eyebrow": "Pure meat freeze-dried · Training treats",
            "tagline": "Break one open to see the fibers—even picky cats dive in",
            "summary": "Pure meat freeze-dried treats in pale cream and soft pink; break one apart and you can see clear meat fibers. Use them as training rewards or crumble them over kibble—picky cats bury their heads and finish the bowl.",
            "stats": [("Pure meat", "Single protein"), ("500 g", "Long-lasting bag"), ("Versatile", "Reward or topper")],
            "highlights": [
                {"icon": "heart", "title": "Pure meat, freeze-dried", "desc": "Break it open and see real meat fibers—not pressed crumbs."},
                {"icon": "sparkle", "title": "Training ace", "desc": "Small pieces are easy to hold—cats learn sit and shake fast."},
                {"icon": "bowl", "title": "Meal topper", "desc": "Crumble over kibble and picky cats start eating right away."},
                {"icon": "box", "title": "500 g big bag", "desc": "One big bag lasts ages—great value."},
            ],
            "showcase": [
                {"img": "images/story/p28-detail.jpg", "tag": "Detail 01", "title": "Meat fibers in every piece",
                 "desc": "Pale cream and pink freeze-dried cubes show wispy meat fibers where they break.",
                 "bullets": ["Whole freeze-dried chunks, not pressed minced bits", "Cream and pink hues with clear meat texture", "Small cubes—one bite per reward, no choking"]},
                {"img": "images/story/p28-scene.jpg", "tag": "Scene 02", "title": "Afternoon snack on the coffee table",
                 "desc": "The cat settles beside the wooden coffee table, half kibble and half treats in the bowl—can't stop eating.",
                 "bullets": ["Works as training rewards, meal toppers or everyday snacks", "A 500 g bag lasts several months at a few pieces a day", "Crumble over kibble—even fussy cats dig in"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-28"), ("Net weight", "500 g"), ("For pets", "Cats"),
                      ("Formula", "Pure meat, freeze-dried"), ("Form", "Small freeze-dried meat cubes"), ("Serving", "Direct / rehydrated / as topper"), ("Shelf life", "18 months")],
            "box": ["Freeze-dried cat treats 500 g ×1", "Bag clip ×1"],
            "faq": [
                {"q": "Is it really pure meat?", "a": "Yes—pure meat freeze-dried; break a piece and you'll see clear fibers, not pressed mince."},
                {"q": "How much per day?", "a": "Treats should be a small share of daily calories—a few pieces per training session is plenty."},
                {"q": "Can I rehydrate them?", "a": "Yes, soak in warm water to encourage drinking, or crumble over food."},
            ],
            "scene_tags": ["Training rewards", "Picky cats", "Meal topper", "Everyday treats"],
            "alts": {"scene": "A cat eating from a bowl of kibble mixed with freeze-dried meat pieces beside a wooden coffee table", "detail": "Macro close-up of pure meat freeze-dried cubes on a ceramic dish and wood surface showing meat fibers"},
        },
    },

    # ------------------------------------------------------------------ 29 犬用全价粮 1.5kg
    29: {
        "zh": {
            "eyebrow": "犬用全价干粮 · 小包装",
            "tagline": "先买小袋试试，合适再囤大包装",
            "summary": "犬用全价干粮，1.5kg 小包装方便先给狗狗试吃；颗粒大小适中、色泽金黄，小型犬嚼起来不费劲，拌着喂食器出的粮一起喂，碗每天舔得干干净净。",
            "stats": [("1.5kg", "小包装试吃"), ("全价", "日常干粮"), ("适中", "颗粒大小")],
            "highlights": [
                {"icon": "leaf", "title": "犬用全价营养", "desc": "日常所需营养均衡，单喂或拌粮都行。"},
                {"icon": "scale", "title": "颗粒大小适中", "desc": "小型犬也嚼得动，吃起来不费劲。"},
                {"icon": "box", "title": "1.5kg 小包装", "desc": "日期新鲜，先试吃再决定要不要囤。"},
                {"icon": "sparkle", "title": "色泽金黄", "desc": "颗粒均匀、酥脆适口，狗狗爱吃。"},
            ],
            "showcase": [
                {"img": "images/story/p29-detail.jpg", "tag": "细节 01", "title": "金黄颗粒的均匀形状",
                 "desc": "微距看颗粒大小适中、色泽金黄，表面酥脆质地清晰。",
                 "bullets": ["颗粒均匀，大小适合小型犬咀嚼", "色泽金黄，烘焙程度均匀", "质地酥脆，狗狗咬得动也爱吃"]},
                {"img": "images/story/p29-scene.jpg", "tag": "场景 02", "title": "温馨厨房里的小狗饭点",
                 "desc": "小狗在浅木色地板上低头吃狗粮，旁边放着无字牛皮纸小粮袋和绿植。",
                 "bullets": ["适合小型犬日常喂养与试吃", "小包装方便囤，也不容易受潮", "可搭配喂食器定时定量出粮"]},
            ],
            "specs": [("品牌", "PurrFeeder"), ("型号", "PF-29"), ("净含量", "1.5kg"), ("适用宠物", "成犬 / 小型犬"),
                      ("配方", "犬用全价干粮"), ("颗粒形态", "金黄适中颗粒"), ("包装", "小号密封袋"), ("保质期", "18 个月")],
            "box": ["犬用全价粮 1.5kg ×1", "封口夹 ×1"],
            "faq": [
                {"q": "小型犬能嚼得动吗？", "a": "颗粒大小适中，小型犬咀嚼不费劲，成年犬也能直接吃。"},
                {"q": "适合幼犬吗？", "a": "这款面向成犬与小型犬；幼犬建议选择专门的幼犬配方。"},
                {"q": "可以和冻干拌着喂吗？", "a": "可以，搭配冻干或湿粮拌喂都合适。"},
            ],
            "scene_tags": ["小型犬", "试吃装", "日常干粮", "搭配喂食器"],
            "alts": {"scene": "温馨厨房浅木色地板上小型犬低头吃碗里的 PurrFeeder 犬用全价粮，旁边有牛皮纸粮袋和绿植", "detail": "犬用全价粮金黄颗粒的微距特写，形状均匀酥脆"},
        },
        "en": {
            "eyebrow": "Complete dog food · Small bag",
            "tagline": "Try a small bag first; stock up when it suits",
            "summary": "Complete dry food for dogs in a handy 1.5 kg bag for trying first. Medium-sized golden kibble is easy for small dogs to chew; served alongside portions from the feeder, the bowl gets licked clean every day.",
            "stats": [("1.5 kg", "Try-size bag"), ("Complete", "Everyday dry food"), ("Right-sized", "Kibble")],
            "highlights": [
                {"icon": "leaf", "title": "Complete dog nutrition", "desc": "Balanced daily nutrition—serve alone or mixed."},
                {"icon": "scale", "title": "Right-sized kibble", "desc": "Small dogs chew it comfortably."},
                {"icon": "box", "title": "1.5 kg small bag", "desc": "Fresh dates—try before buying in bulk."},
                {"icon": "sparkle", "title": "Golden and crunchy", "desc": "Even, crisp kibble dogs actually enjoy."},
            ],
            "showcase": [
                {"img": "images/story/p29-detail.jpg", "tag": "Detail 01", "title": "Golden kibble, even shape",
                 "desc": "Macro view: medium-sized golden kibble with a clearly crisp surface.",
                 "bullets": ["Uniform kibble sized for small dogs to chew", "Golden and evenly baked", "Crisp texture dogs can bite and enjoy"]},
                {"img": "images/story/p29-scene.jpg", "tag": "Scene 02", "title": "Dinner in a cozy kitchen",
                 "desc": "A small dog eats from its bowl on the light wood floor beside a plain kraft bag and a plant.",
                 "bullets": ["For everyday feeding and trying out with small dogs", "Small bag is easy to stock and stays fresh", "Pairs with timed portions from the feeder"]},
            ],
            "specs": [("Brand", "PurrFeeder"), ("Model", "PF-29"), ("Net weight", "1.5 kg"), ("For pets", "Adult / small dogs"),
                      ("Formula", "Complete dry dog food"), ("Kibble", "Golden, medium pieces"), ("Packaging", "Small resealable bag"), ("Shelf life", "18 months")],
            "box": ["Complete dog food 1.5 kg ×1", "Bag clip ×1"],
            "faq": [
                {"q": "Can small dogs chew it?", "a": "The kibble is medium-sized—easy for small dogs to chew and fine for adult dogs too."},
                {"q": "Is it for puppies?", "a": "This is for adult and small dogs; for puppies, choose a dedicated puppy formula."},
                {"q": "Can I mix it with freeze-dried food?", "a": "Yes, it mixes well with freeze-dried toppers or wet food."},
            ],
            "scene_tags": ["Small dogs", "Try-size pack", "Everyday kibble", "Feeder pairing"],
            "alts": {"scene": "A small dog eating PurrFeeder complete dog food on a cozy kitchen wood floor beside a kraft bag and a plant", "detail": "Macro close-up of golden complete dog kibble, evenly shaped and crisp"},
        },
    },
}


# ---------------------------------------------------------------------------
# 图片清单与查询接口
# ---------------------------------------------------------------------------

def hero_image(product_id: int) -> str | None:
    """详情长图区首屏场景图路径（相对 static/）；无专属配图的商品返回 None。"""
    if product_id in STORY:
        return f"images/story/p{product_id:02d}-scene.jpg"
    return None


def detail_image(product_id: int) -> str | None:
    if product_id in STORY:
        return f"images/story/p{product_id:02d}-detail.jpg"
    return None


def _story_image_rows() -> dict[int, list[dict]]:
    """全量商品的专属配图（#1 旗舰款主图位保留原有演示图，不参与 gallery 迁移）。"""
    rows: dict[int, list[dict]] = {}
    for pid, item in STORY.items():
        zh = item["zh"]["alts"]
        en = item["en"]["alts"]
        rows[pid] = [
            {"url": f"images/story/p{pid:02d}-scene.jpg", "alt_zh": zh["scene"], "alt_en": en["scene"], "kind": "scene"},
            {"url": f"images/story/p{pid:02d}-detail.jpg", "alt_zh": zh["detail"], "alt_en": en["detail"], "kind": "detail"},
        ]
    return rows


STORY_IMAGES: dict[int, list[dict]] = _story_image_rows()


def gallery_for(product_id: int, lang: str = "zh") -> list[dict]:
    """某商品除主图外的 2 张 gallery 图（按语言给 alt）；无专属配图的商品返回空列表。"""
    out = []
    for im in STORY_IMAGES.get(product_id, []):
        out.append({"url": im["url"], "alt": im["alt_en"] if lang == "en" else im["alt_zh"], "kind": im["kind"]})
    return out


def story_alt_for(product_id: int, url: str, lang: str = "zh") -> str | None:
    """按图片 url 取该商品 story 图的本地化 alt；不是 story 图则返回 None。"""
    for im in STORY_IMAGES.get(product_id, []):
        if im["url"] == url:
            return im["alt_en"] if lang == "en" else im["alt_zh"]
    return None


def _has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text or ""))


_SEED_TEXT_CACHE: dict | None = None


def _seed_texts() -> dict:
    """种子商品的中英文名称/描述，用于判断后台是否改过文案。"""
    global _SEED_TEXT_CACHE
    if _SEED_TEXT_CACHE is None:
        from .seed_data import build_products

        _SEED_TEXT_CACHE = {
            p["id"]: (p["name"], p["description"], p["name_en"], p["description_en"])
            for p in build_products()
        }
    return _SEED_TEXT_CACHE


def _is_customized(product: dict) -> bool:
    """后台是否改过这个商品的名称或描述。改过就说明静态详情文案已过期，需要降级为按数据库字段生成。"""
    seed = _seed_texts().get(product.get("id"))
    if not seed:
        return True
    for key, default in zip(("name", "description", "name_en", "description_en"), seed):
        if key in product and (product.get(key) or "") != (default or ""):
            return True
    return False


def _fallback_story(product: dict, lang: str) -> dict:
    """未收录详情文案的新商品：按数据库字段拼一份通用详情内容（不 500、不出现未翻译汉字的英文页）。"""
    en = lang == "en"
    name = product.get("display_name") or product.get("name") or ("PurrFeeder" if en else "PurrFeeder 商品")
    desc = product.get("display_description") or product.get("description") or ""
    if en and _has_cjk(desc):
        desc = "PurrFeeder pet supply in the official store, backed by 30-day returns and a 2-year warranty."
    product_id = int(product.get("id") or 0)
    model = "PF-01" if product_id == 1 else f"PF-{product_id:02d}"
    if en:
        return {
            "eyebrow": "PurrFeeder official",
            "tagline": name,
            "summary": desc or "A PurrFeeder pet product built for everyday feeding and care.",
            "stats": [("PurrFeeder", "Official store"), ("2 years", "Warranty"), ("30 days", "Easy returns")],
            "highlights": [
                {"icon": "clock", "title": "Timed, portioned care", "desc": "Reliable scheduling keeps daily routines on track."},
                {"icon": "clean", "title": "Easy to clean", "desc": "Detachable parts rinse clean in no time."},
                {"icon": "shield", "title": "Safe materials", "desc": "Food-contact materials chosen for daily use."},
                {"icon": "seal", "title": "Freshness in mind", "desc": "Sealed storage helps keep food fresh."},
            ],
            "showcase": [],
            "specs": [("Brand", "PurrFeeder"), ("Model", model)],
            "box": [],
            "faq": [
                {"q": "How long does shipping take?", "a": "Ships from our North America warehouse in 2–3 business days, with tracking in your account."},
                {"q": "What is the return policy?", "a": "30-day returns and a 2-year warranty."},
                {"q": "Does it fit PurrFeeder feeders?", "a": "Check the product category or model number—accessories match the listed feeder models."},
            ],
            "scene_tags": [],
            "alts": {"scene": name, "detail": name},
            "is_fallback": True,
        }
    return {
        "eyebrow": "PurrFeeder 官方商品",
        "tagline": name,
        "summary": desc or "PurrFeeder 官方出品的宠物用品，为日常喂养与护理而设计。",
        "stats": [("PurrFeeder", "品牌直营"), ("2 年", "质保"), ("30 天", "无理由退换")],
        "highlights": [
            {"icon": "clock", "title": "定时定量省心", "desc": "按计划执行，日常喂养更省心。"},
            {"icon": "clean", "title": "易拆易清洗", "desc": "可拆部件水冲即净，日常打理不费事。"},
            {"icon": "shield", "title": "安心材质", "desc": "食品级接触材质，日常使用更放心。"},
            {"icon": "seal", "title": "密封保鲜", "desc": "密封设计帮助保持粮食新鲜。"},
        ],
        "showcase": [],
        "specs": [("品牌", "PurrFeeder"), ("型号", model)],
        "box": [],
        "faq": [
            {"q": "多久发货？", "a": "北美海外仓 2–3 个工作日发货，发货后可在账户页查看物流追踪。"},
            {"q": "退换政策是什么？", "a": "30 天无理由退换，两年质保。"},
            {"q": "适配 PurrFeeder 喂食器吗？", "a": "主机与配件按型号匹配，下单前可在商品列表按品类筛选。"},
        ],
        "scene_tags": [],
        "alts": {"scene": name, "detail": name},
        "is_fallback": True,
    }


def get_product_story(product_id: int, lang: str = "zh", product: dict | None = None) -> dict:
    """取某商品的详情文案与配图信息。

    - 已收录：返回 STORY[product_id][lang] 的浅拷贝，并补上 hero_img / showcase 的 alt。
    - 未收录：若传入 product 则生成通用降级内容；否则返回一个不含配图的最小降级结构。
    """
    lang = "en" if lang == "en" else "zh"
    if product_id in STORY:
        if product is not None and _is_customized(product):
            # 后台改过名称/描述：静态写死的文案和图片说明会和后台新文案打架，改为按数据库字段生成
            fb = _fallback_story(product, lang)
            fb["product_id"] = product_id
            return fb
        data = copy.deepcopy(STORY[product_id][lang])
        data["product_id"] = product_id
        data["hero_img"] = hero_image(product_id)
        data["is_fallback"] = False
        # showcase 的图片 alt：detail 用 alts.detail，scene 用 alts.scene
        for sc in data.get("showcase", []):
            sc["alt"] = data["alts"]["detail"] if sc["img"].endswith("-detail.jpg") else data["alts"]["scene"]
        return data
    if product is not None:
        product = dict(product)
        product.setdefault("id", product_id)
        return _fallback_story(product, lang)
    # 无数据库字段可用时给最小结构（模板仍可安全渲染）
    return _fallback_story({"id": product_id, "display_name": "PurrFeeder", "description": ""}, lang)