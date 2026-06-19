# -*- coding: utf-8 -*-
"""
剧本杀轻量分角助手 - 命令行版
面向 DM、车头、剧本杀群管理员
"""

import sys
import itertools
from dataclasses import dataclass, field
from typing import List, Dict, Tuple, Optional

# ===================== 数据结构 =====================

@dataclass
class Character:
    code: str          
    gender: str        
    tags: List[str]    
    is_killer: bool = False
    is_lead: bool = False
    is_emotional_heavy: bool = False
    is_newbie_friendly: Optional[bool] = None
    desc: str = ""

@dataclass
class Player:
    name: str
    gender: str = ""
    wants: List[str] = field(default_factory=list)
    rejects: List[str] = field(default_factory=list)
    accepts: List[str] = field(default_factory=list)
    is_newbie: bool = False
    no_cross_play: bool = False
    want_relaxed: bool = False
    no_emotional_heavy: bool = False
    can_be_killer: bool = False
    wants_killer: bool = False
    wants_lead: bool = False
    no_lead: bool = False

@dataclass
class Assignment:
    player: Player
    character: Character
    score: float
    reasons: List[str]
    conflicts: List[str]

# ===================== 标签体系 =====================

TAG_CATEGORIES = {
    "推理": "type",
    "情感": "type",
    "欢乐": "type",
    "恐怖": "type",
    "机制": "type",
    "阵营": "type",
    "硬核": "type",
    "还原": "type",
    "沉浸": "type",
    "治愈": "type",
    "撕逼": "type",
    "烧脑": "type",
}

GENDER_MAP = {"男": "male", "女": "female", "m": "male", "f": "female", "male": "male", "female": "female"}

def parse_gender(s: str) -> str:
    s = s.strip().lower()
    if s in ("男", "m", "male", "男生", "帅哥"):
        return "male"
    if s in ("女", "f", "female", "女生", "美女"):
        return "female"
    return ""

# ===================== 评分算法 =====================

BASE_SCORE = 100.0

def calculate_match(player: Player, char: Character) -> Tuple[float, List[str], List[str]]:
    score = BASE_SCORE
    reasons = []
    conflicts = []

    # 性别 / 反串
    if player.gender and char.gender:
        if player.gender != char.gender:
            if player.no_cross_play:
                score -= 999
                conflicts.append("拒绝反串但角色性别不匹配")
            else:
                score -= 10
                reasons.append("需要反串")
        else:
            score += 5
            reasons.append("性别匹配")

    # 新手友好
    if player.is_newbie:
        if char.is_newbie_friendly is True:
            score += 20
            reasons.append("新手友好角色")
        elif char.is_newbie_friendly is False:
            score -= 25
            conflicts.append("新手玩家分到了非新手友好角色")

    # 凶手位
    if char.is_killer:
        if player.wants_killer:
            score += 30
            reasons.append("想要凶手位")
        elif player.can_be_killer:
            score += 5
            reasons.append("可接受凶手")
        else:
            score -= 50
            conflicts.append("玩家未明确接受凶手位")

    # C位 / 主导位
    if char.is_lead:
        if player.wants_lead:
            score += 20
            reasons.append("想要C位/主导位")
        elif player.no_lead:
            score -= 40
            conflicts.append("玩家不想玩C位")
        else:
            score += 3

    # 情感重压
    if char.is_emotional_heavy:
        if player.no_emotional_heavy:
            score -= 60
            conflicts.append("玩家拒绝情感重压")
        else:
            score += 2

    # 想轻松
    if player.want_relaxed:
        heavy_tags = {"硬核", "烧脑", "恐怖", "情感重压"}
        if heavy_tags & set(char.tags):
            score -= 15
        else:
            score += 8
            reasons.append("节奏相对轻松")

    # 标签匹配：想要
    char_tag_set = set(char.tags)
    for want in player.wants:
        if want in char_tag_set:
            score += 25
            reasons.append(f"匹配偏好：{want}")
        else:
            score -= 5

    # 标签匹配：拒绝
    for reject in player.rejects:
        if reject in char_tag_set:
            score -= 40
            conflicts.append(f"踩雷标签：{reject}")

    # 标签匹配：可接受（轻微加分）
    for accept in player.accepts:
        if accept in char_tag_set:
            score += 8

    return score, reasons, conflicts

# ===================== 分配算法 =====================

def find_best_assignments(players: List[Player], characters: List[Character], top_n: int = 3) -> List[List[Assignment]]:
    n = len(players)
    m = len(characters)
    if n > m:
        raise ValueError(f"玩家人数({n})超过角色数({m})")

    score_matrix = {}
    reason_matrix = {}
    conflict_matrix = {}
    for i, p in enumerate(players):
        for j, c in enumerate(characters):
            s, r, cf = calculate_match(p, c)
            score_matrix[(i, j)] = s
            reason_matrix[(i, j)] = r
            conflict_matrix[(i, j)] = cf

    best_plans = []

    char_indices = list(range(m))
    for combo in itertools.permutations(char_indices, n):
        total_score = 0
        assignments = []
        valid = True
        for player_idx, char_idx in enumerate(combo):
            s = score_matrix[(player_idx, char_idx)]
            if s < 0:
                valid = False
                break
            total_score += s
            assignments.append(Assignment(
                player=players[player_idx],
                character=characters[char_idx],
                score=s,
                reasons=reason_matrix[(player_idx, char_idx)],
                conflicts=conflict_matrix[(player_idx, char_idx)],
            ))
        if not valid:
            continue

        best_plans.append((total_score, assignments))
        best_plans.sort(key=lambda x: -x[0])
        if len(best_plans) > top_n:
            best_plans = best_plans[:top_n]

    if not best_plans:
        # 放宽条件，允许负分方案
        for combo in itertools.permutations(char_indices, n):
            total_score = 0
            assignments = []
            for player_idx, char_idx in enumerate(combo):
                s = score_matrix[(player_idx, char_idx)]
                total_score += s
                assignments.append(Assignment(
                    player=players[player_idx],
                    character=characters[char_idx],
                    score=s,
                    reasons=reason_matrix[(player_idx, char_idx)],
                    conflicts=conflict_matrix[(player_idx, char_idx)],
                ))
            best_plans.append((total_score, assignments))
            best_plans.sort(key=lambda x: -x[0])
            if len(best_plans) > top_n:
                best_plans = best_plans[:top_n]

    return [plan[1] for plan in best_plans]

# ===================== 玩家偏好解析 =====================

PREFERENCE_KEYWORDS = {
    "拒绝反串": ("no_cross_play", True),
    "不反串": ("no_cross_play", True),
    "可反串": ("no_cross_play", False),
    "可接受反串": ("no_cross_play", False),
    "新手": ("is_newbie", True),
    "萌新": ("is_newbie", True),
    "老手": ("is_newbie", False),
    "想轻松": ("want_relaxed", True),
    "要轻松": ("want_relaxed", True),
    "轻松": ("want_relaxed", True),
    "不要情感重压": ("no_emotional_heavy", True),
    "拒绝情感": ("no_emotional_heavy", True),
    "不要情感": ("no_emotional_heavy", True),
    "情感重压": ("wants", "情感"),
    "可接受凶手": ("can_be_killer", True),
    "可以凶手": ("can_be_killer", True),
    "接受凶手": ("can_be_killer", True),
    "想要凶手": ("wants_killer", True),
    "想玩凶手": ("wants_killer", True),
    "要凶手": ("wants_killer", True),
    "凶手": ("accepts", "凶手"),
    "不要凶手": ("can_be_killer", False),
    "拒绝凶手": ("can_be_killer", False),
    "想要C位": ("wants_lead", True),
    "想C": ("wants_lead", True),
    "要C位": ("wants_lead", True),
    "不要C位": ("no_lead", True),
    "拒绝C位": ("no_lead", True),
    "不C": ("no_lead", True),
}

def parse_player_preference(name: str, pref_text: str) -> Player:
    player = Player(name=name.strip())

    gender = parse_gender(name)
    if gender:
        player.gender = gender

    parts = [p.strip() for p in pref_text.replace("，", "/").replace("、", "/").replace(" ", "/").split("/") if p.strip()]

    for part in parts:
        matched = False
        for kw, (attr, val) in PREFERENCE_KEYWORDS.items():
            if kw in part:
                if attr in ("wants", "rejects", "accepts"):
                    getattr(player, attr).append(val)
                else:
                    setattr(player, attr, val)
                matched = True
                break
        if not matched:
            gen = parse_gender(part)
            if gen:
                player.gender = gen
            elif part.startswith("想要") or part.startswith("喜欢") or part.startswith("想玩") or part.startswith("要玩"):
                tag = part[2:].strip()
                if tag:
                    player.wants.append(tag)
            elif part.startswith("不要") or part.startswith("拒绝") or part.startswith("怕") or part.startswith("不玩") or part.startswith("不想") or part.startswith("讨厌"):
                if part.startswith("不玩") or part.startswith("不想"):
                    tag = part[2:].strip()
                else:
                    tag = part[2:].strip()
                if tag:
                    player.rejects.append(tag)
            elif part.startswith("可") or part.startswith("接受"):
                tag = part[1:].strip() if part.startswith("可") else part[2:].strip()
                if tag:
                    player.accepts.append(tag)
            else:
                player.wants.append(part)

    return player

# ===================== 角色录入解析 =====================

def parse_character(line: str) -> Optional[Character]:
    line = line.strip()
    if not line:
        return None

    parts = [p.strip() for p in line.replace("，", " ").replace("、", " ").split() if p.strip()]
    if not parts:
        return None

    code = parts[0]
    gender = ""
    tags = []
    is_killer = False
    is_lead = False
    is_emotional_heavy = False
    is_newbie_friendly = None
    desc = ""

    for p in parts[1:]:
        g = parse_gender(p)
        if g and not gender:
            gender = g
            continue
        if p in ("凶手", "真凶", "凶手位"):
            is_killer = True
            tags.append("凶手")
        elif p in ("C位", "主C", "主导", "核心"):
            is_lead = True
            tags.append("C位")
        elif p in ("情感重", "情感重压", "大哭"):
            is_emotional_heavy = True
            tags.append("情感重压")
        elif p in ("新手友好", "萌新友好", "简单", "新手"):
            is_newbie_friendly = True
            tags.append("新手友好")
        elif p in ("难", "硬核", "烧脑", "高难度", "非新手"):
            is_newbie_friendly = False
            tags.append(p)
        else:
            tags.append(p)

    if not gender and len(parts) >= 2:
        for p in parts[1:]:
            g = parse_gender(p)
            if g:
                gender = g
                break

    return Character(
        code=code,
        gender=gender,
        tags=tags,
        is_killer=is_killer,
        is_lead=is_lead,
        is_emotional_heavy=is_emotional_heavy,
        is_newbie_friendly=is_newbie_friendly,
        desc=desc,
    )

# ===================== 输出格式化 =====================

def print_plan(assignments: List[Assignment], plan_name: str = "主方案"):
    print(f"\n{'='*50}")
    print(f"  🎭 {plan_name}")
    print(f"{'='*50}")

    total_score = sum(a.score for a in assignments)
    has_conflict = any(a.conflicts for a in assignments)

    for a in assignments:
        status = "⚠️ " if a.conflicts else "✅"
        print(f"\n{status} {a.player.name} → 角色【{a.character.code}】")
        print(f"   匹配分：{a.score:.0f} / 性别：{a.character.gender or '未知'}")

        if a.reasons:
            print(f"   匹配理由：")
            for r in a.reasons:
                print(f"     · {r}")

        if a.conflicts:
            print(f"   ⚠️ 冲突提醒：")
            for c in a.conflicts:
                print(f"     · {c}")

        if a.character.tags:
            visible_tags = [t for t in a.character.tags if t not in ("凶手", "C位")]
            if visible_tags:
                print(f"   角色标签：{' / '.join(visible_tags)}")

    print(f"\n📊 方案总匹配分：{total_score:.0f}")
    if has_conflict:
        print(f"   ⚠️ 方案存在冲突，请斟酌")
    else:
        print(f"   ✅ 无明显冲突")

def print_all_plans(plans: List[List[Assignment]]):
    if not plans:
        print("❌ 没有找到可行的分配方案")
        return

    print_plan(plans[0], "主方案（推荐）")

    for i, plan in enumerate(plans[1:], start=2):
        print_plan(plan, f"备选方案 {i-1}")

# ===================== 微信群确认文案 =====================

def generate_wechat_text(assignments: List[Assignment], script_name: str = "") -> str:
    lines = []
    lines.append("📢 分角确认通知")
    if script_name:
        lines.append(f"🎬 剧本：{script_name}")
    lines.append("")

    for idx, a in enumerate(assignments, start=1):
        char = a.character
        hints = []
        if char.gender:
            hints.append("男" if char.gender == "male" else "女")
        visible_tags = [t for t in char.tags if t not in ("凶手", "C位", "情感重压", "新手友好")]
        if char.is_newbie_friendly is True:
            hints.append("新手友好")
        if visible_tags:
            hints.extend(visible_tags[:2])

        hint_str = " · ".join(hints) if hints else "神秘角色"

        lines.append(f"{idx}. @{a.player.name}")
        lines.append(f"   角色：{char.code}")
        lines.append(f"   入场提示：{hint_str}")
        lines.append("")

    lines.append("📌 请各位确认角色，有问题随时戳DM~")
    lines.append("🎮 祝大家游戏愉快！")

    return "\n".join(lines)

# ===================== 命令行交互 =====================

BANNER = r"""
  ______           _   _  _           
 |  ____|         | | (_)(_)          
 | |__  _ __    ___| |_ _  _  __ _ ___ 
 |  __|| '_ \  / _ \ __| || |/ _` / __|
 | |___| | | ||  __/ |_| || | (_| \__ \
 |_____|_| |_| \___|\__|_|/ |\__,_|___/
                        _/ |          
                       |__/           
    轻量分角助手 · 命令行版
"""

def input_with_default(prompt: str, default: str = "") -> str:
    if default:
        result = input(f"{prompt}（回车默认: {default}）: ").strip()
        return result if result else default
    return input(prompt + ": ").strip()

def interactive_mode():
    print(BANNER)
    print("  面向 DM / 车头 / 剧本杀群管理员")
    print("  输入数据 → 智能匹配 → 一键复制微信群文案")
    print()

    script_name = input_with_default("📝 剧本名称（可选）", "未命名剧本")
    print()

    # 录入角色
    print("🎭 第1步：录入角色信息")
    print("   格式：角色代号 性别 标签1 标签2 ... [凶手] [C位] [新手友好]")
    print("   示例：阿宁 女 推理 硬核 凶手 C位")
    print("   输入空行结束")
    print()

    characters = []
    i = 1
    while True:
        line = input(f"  角色{i}: ").strip()
        if not line:
            break
        c = parse_character(line)
        if c:
            characters.append(c)
            i += 1
        else:
            print("   ⚠️ 无法识别，请重新输入")

    if not characters:
        print("❌ 至少需要录入一个角色")
        return

    print(f"\n✅ 已录入 {len(characters)} 个角色：")
    for c in characters:
        gender_str = "男" if c.gender == "male" else ("女" if c.gender == "female" else "?")
        extra = []
        if c.is_killer:
            extra.append("🔪凶手")
        if c.is_lead:
            extra.append("⭐C位")
        if c.is_emotional_heavy:
            extra.append("💧情感重")
        if c.is_newbie_friendly is False:
            extra.append("⚠️非新手友好")
        extra_str = " ".join(extra)
        print(f"   [{gender_str}] {c.code} - {' '.join(c.tags)} {extra_str}")

    print()

    # 录入玩家
    print(f"👥 第2步：录入玩家偏好（共 {len(characters)} 人）")
    print("   格式：玩家名 偏好1/偏好2/偏好3...")
    print("   支持关键词：想要X、不要X、新手、拒绝反串、可接受凶手、想轻松、不要情感重压 等")
    print("   示例：阿宁 想要推理/拒绝反串/可接受凶手")
    print("   示例：小周 新手/想轻松/不要情感重压")
    print()

    players = []
    for i in range(len(characters)):
        while True:
            line = input(f"  玩家{i+1}: ").strip()
            if not line:
                if players:
                    break
                print("   ⚠️ 请至少输入一个玩家")
                continue

            if " " in line:
                name, pref = line.split(" ", 1)
            else:
                name = line
                pref = ""

            player = parse_player_preference(name, pref)
            players.append(player)
            break
        if len(players) >= len(characters):
            break

    if len(players) < len(characters):
        print(f"\n⚠️ 只录入了 {len(players)} 位玩家，角色有 {len(characters)} 个")
        print("   将按现有玩家分配，剩余角色留空")

    print(f"\n✅ 已录入 {len(players)} 位玩家：")
    for p in players:
        info = []
        if p.gender:
            info.append("男" if p.gender == "male" else "女")
        if p.is_newbie:
            info.append("新手")
        else:
            info.append("老手")
        if p.no_cross_play:
            info.append("拒反串")
        else:
            info.append("可反串")
        if p.want_relaxed:
            info.append("想轻松")
        if p.no_emotional_heavy:
            info.append("拒情感重压")
        if p.wants:
            info.append("想要:" + ",".join(p.wants))
        if p.rejects:
            info.append("拒绝:" + ",".join(p.rejects))
        if p.accepts:
            info.append("接受:" + ",".join(p.accepts))
        if p.wants_killer:
            info.append("要凶手")
        elif p.can_be_killer:
            info.append("可凶手")
        else:
            info.append("拒凶手")
        if p.wants_lead:
            info.append("要C位")
        elif p.no_lead:
            info.append("拒C位")
        print(f"   {p.name}: {' | '.join(info)}")

    # 计算分配
    print("\n🔄 正在匹配最优分配方案...")
    try:
        plans = find_best_assignments(players, characters, top_n=3)
    except ValueError as e:
        print(f"❌ {e}")
        return

    # 输出结果
    print_all_plans(plans)

    # 微信群文案
    print(f"\n{'='*50}")
    print("  💬 微信群分角确认文案（可直接复制）")
    print(f"{'='*50}")
    wechat_text = generate_wechat_text(plans[0], script_name)
    print()
    print(wechat_text)
    print()

    # 保存到文件
    save = input_with_default("\n💾 是否保存结果到文件？(y/n)", "n")
    if save.lower() in ("y", "yes", "是"):
        filename = f"分角结果_{script_name}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"剧本：{script_name}\n")
            f.write(f"角色数：{len(characters)}  玩家数：{len(players)}\n\n")
            for idx, plan in enumerate(plans, start=1):
                f.write(f"\n{'='*50}\n")
                f.write(f"  方案{idx}：{'主方案' if idx == 1 else f'备选{idx-1}'}\n")
                f.write(f"{'='*50}\n\n")
                for a in plan:
                    f.write(f"{a.player.name} → {a.character.code}（{a.score:.0f}分）\n")
                    if a.reasons:
                        f.write(f"  理由：{'; '.join(a.reasons)}\n")
                    if a.conflicts:
                        f.write(f"  冲突：{'; '.join(a.conflicts)}\n")
                    f.write("\n")

            f.write(f"\n{'='*50}\n")
            f.write("  微信群确认文案\n")
            f.write(f"{'='*50}\n\n")
            f.write(wechat_text)
            f.write("\n")

        print(f"✅ 已保存到 {filename}")

    print("\n👋 分角完成！祝开本顺利~")

# ===================== 快速测试模式 =====================

SAMPLE_SCRIPT = {
    "name": "雾夜推理社",
    "characters": [
        "阿宁 女 推理 硬核 凶手 C位 非新手",
        "慕白 男 推理 还原 新手友好",
        "林深 男 情感 沉浸 C位 情感重压",
        "苏晚 女 情感 治愈 新手友好",
        "老陈 男 机制 阵营 欢乐 新手友好",
        "小棠 女 欢乐 撕逼 机制",
    ],
    "players": [
        "阿宁 想要推理/拒绝反串/可接受凶手",
        "小周 新手/想轻松/不要情感重压",
        "老王 老手/想要推理/想玩凶手/拒绝反串",
        "丽丽 想要情感/喜欢沉浸/可反串",
        "大飞 欢乐/机制/不玩情感",
        "小美 新手/想轻松/想要治愈",
    ]
}

def demo_mode():
    print(BANNER)
    print("  🎮 演示模式 - 使用示例剧本《雾夜推理社》")
    print()

    characters = []
    for line in SAMPLE_SCRIPT["characters"]:
        c = parse_character(line)
        if c:
            characters.append(c)

    players = []
    for line in SAMPLE_SCRIPT["players"]:
        name, pref = line.split(" ", 1)
        players.append(parse_player_preference(name, pref))

    print("🎭 角色列表：")
    for c in characters:
        gender_str = "男" if c.gender == "male" else ("女" if c.gender == "female" else "?")
        extra = []
        if c.is_killer:
            extra.append("🔪凶手")
        if c.is_lead:
            extra.append("⭐C位")
        if c.is_emotional_heavy:
            extra.append("💧情感重")
        if c.is_newbie_friendly is False:
            extra.append("⚠️非新手")
        print(f"   [{gender_str}] {c.code} - {' '.join(c.tags)} {' '.join(extra)}")

    print("\n👥 玩家列表：")
    for p in players:
        info = []
        if p.gender:
            info.append("男" if p.gender == "male" else "女")
        if p.is_newbie:
            info.append("新手")
        else:
            info.append("老手")
        if p.no_cross_play:
            info.append("拒反串")
        else:
            info.append("可反串")
        if p.want_relaxed:
            info.append("想轻松")
        if p.no_emotional_heavy:
            info.append("拒情感重压")
        if p.wants:
            info.append("想要:" + ",".join(p.wants))
        if p.rejects:
            info.append("拒绝:" + ",".join(p.rejects))
        if p.accepts:
            info.append("接受:" + ",".join(p.accepts))
        if p.wants_killer:
            info.append("要凶手")
        elif p.can_be_killer:
            info.append("可凶手")
        else:
            info.append("拒凶手")
        if p.wants_lead:
            info.append("要C位")
        elif p.no_lead:
            info.append("拒C位")
        print(f"   {p.name}: {' | '.join(info)}")

    print("\n🔄 正在匹配最优分配方案...")
    plans = find_best_assignments(players, characters, top_n=3)

    print_all_plans(plans)

    print(f"\n{'='*50}")
    print("  💬 微信群分角确认文案（可直接复制）")
    print(f"{'='*50}")
    print()
    print(generate_wechat_text(plans[0], SAMPLE_SCRIPT["name"]))
    print()

    print("💡 提示：运行 python fenjiao.py 进入交互模式，录入你自己的剧本和玩家")
    print("    或者运行 python fenjiao.py --demo 再看一次演示")

# ===================== 入口 =====================

def main():
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg in ("--demo", "-d", "demo"):
            demo_mode()
            return
        elif arg in ("--help", "-h", "help"):
            print("用法：")
            print("  python fenjiao.py          交互模式（默认）")
            print("  python fenjiao.py --demo   演示模式")
            print("  python fenjiao.py --help   显示帮助")
            return

    try:
        interactive_mode()
    except KeyboardInterrupt:
        print("\n\n👋 已取消，再见~")
        return
    except EOFError:
        print("\n\n👋 再见~")
        return

if __name__ == "__main__":
    main()
