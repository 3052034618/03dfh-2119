# -*- coding: utf-8 -*-
"""
剧本杀轻量分角助手 - 命令行版 v2
面向 DM、车头、剧本杀群管理员
支持文件导入导出、临时换人、增强解释
"""

import sys
import os
import csv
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
    rejects_killer: bool = False
    wants_lead: bool = False
    no_lead: bool = False

@dataclass
class Assignment:
    player: Player
    character: Character
    score: float
    reasons: List[str]
    conflicts: List[str]

    @property
    def quality(self) -> str:
        if self.score >= 130:
            return "strong"
        elif self.score >= 100:
            return "ok"
        elif self.score >= 70:
            return "weak"
        else:
            return "bad"

# ===================== 标签体系 =====================

TAG_CATEGORIES = {
    "推理": "type", "情感": "type", "欢乐": "type", "恐怖": "type",
    "机制": "type", "阵营": "type", "硬核": "type", "还原": "type",
    "沉浸": "type", "治愈": "type", "撕逼": "type", "烧脑": "type",
}

def parse_gender(s: str) -> str:
    s = s.strip().lower()
    if s in ("男", "m", "male", "男生", "帅哥"):
        return "male"
    if s in ("女", "f", "female", "女生", "美女"):
        return "female"
    return ""

def gender_display(g: str) -> str:
    if g == "male":
        return "男"
    if g == "female":
        return "女"
    return "?"

# ===================== 评分算法 =====================

BASE_SCORE = 100.0

def calculate_match(player: Player, char: Character) -> Tuple[float, List[str], List[str]]:
    score = BASE_SCORE
    reasons = []
    conflicts = []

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

    if player.is_newbie:
        if char.is_newbie_friendly is True:
            score += 20
            reasons.append("新手友好角色")
        elif char.is_newbie_friendly is False:
            score -= 25
            conflicts.append("新手玩家分到了非新手友好角色")

    if char.is_killer:
        if player.wants_killer:
            score += 30
            reasons.append("想要凶手位")
        elif player.can_be_killer:
            score += 5
            reasons.append("可接受凶手")
        elif player.rejects_killer:
            score -= 80
            conflicts.append("明确拒绝凶手位")
        else:
            score -= 50
            conflicts.append("玩家未明确接受凶手位")

    if char.is_lead:
        if player.wants_lead:
            score += 20
            reasons.append("想要C位/主导位")
        elif player.no_lead:
            score -= 40
            conflicts.append("玩家不想玩C位")
        else:
            score += 3

    if char.is_emotional_heavy:
        if player.no_emotional_heavy:
            score -= 60
            conflicts.append("玩家拒绝情感重压")
        else:
            score += 2

    if player.want_relaxed:
        heavy_tags = {"硬核", "烧脑", "恐怖", "情感重压"}
        if heavy_tags & set(char.tags):
            score -= 15
        else:
            score += 8
            reasons.append("节奏相对轻松")

    char_tag_set = set(char.tags)
    for want in player.wants:
        if want in char_tag_set:
            score += 25
            reasons.append(f"匹配偏好：{want}")
        else:
            score -= 5

    for reject in player.rejects:
        if reject in char_tag_set:
            score -= 40
            conflicts.append(f"踩雷标签：{reject}")

    for accept in player.accepts:
        if accept in char_tag_set:
            score += 8

    return score, reasons, conflicts

# ===================== 分配算法 =====================

def find_best_assignments(players: List[Player], characters: List[Character],
                          top_n: int = 3,
                          fixed: Optional[Dict[int, int]] = None) -> List[List[Assignment]]:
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

    fixed = fixed or {}
    fixed_char_indices = set(fixed.values())
    free_player_indices = [i for i in range(n) if i not in fixed]
    free_char_indices = [j for j in range(m) if j not in fixed_char_indices]

    best_plans = []

    for combo in itertools.permutations(free_char_indices, len(free_player_indices)):
        total_score = 0
        assignments = []
        valid = True

        all_mapping = dict(fixed)
        for pi, ci in zip(free_player_indices, combo):
            all_mapping[pi] = ci

        for player_idx, char_idx in all_mapping.items():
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

        assignments.sort(key=lambda a: a.player.name)
        best_plans.append((total_score, assignments))
        best_plans.sort(key=lambda x: -x[0])
        if len(best_plans) > top_n:
            best_plans = best_plans[:top_n]

    if not best_plans:
        for combo in itertools.permutations(free_char_indices, len(free_player_indices)):
            total_score = 0
            assignments = []

            all_mapping = dict(fixed)
            for pi, ci in zip(free_player_indices, combo):
                all_mapping[pi] = ci

            for player_idx, char_idx in all_mapping.items():
                s = score_matrix[(player_idx, char_idx)]
                total_score += s
                assignments.append(Assignment(
                    player=players[player_idx],
                    character=characters[char_idx],
                    score=s,
                    reasons=reason_matrix[(player_idx, char_idx)],
                    conflicts=conflict_matrix[(player_idx, char_idx)],
                ))

            assignments.sort(key=lambda a: a.player.name)
            best_plans.append((total_score, assignments))
            best_plans.sort(key=lambda x: -x[0])
            if len(best_plans) > top_n:
                best_plans = best_plans[:top_n]

    return [plan[1] for plan in best_plans]

# ===================== 玩家偏好解析 =====================

PREFERENCE_KEYWORDS = [
    ("拒绝反串", ("no_cross_play", True)),
    ("不反串", ("no_cross_play", True)),
    ("可接受反串", ("no_cross_play", False)),
    ("可反串", ("no_cross_play", False)),
    ("新手", ("is_newbie", True)),
    ("萌新", ("is_newbie", True)),
    ("老手", ("is_newbie", False)),
    ("想轻松", ("want_relaxed", True)),
    ("要轻松", ("want_relaxed", True)),
    ("轻松", ("want_relaxed", True)),
    ("不要情感重压", ("no_emotional_heavy", True)),
    ("拒绝情感", ("no_emotional_heavy", True)),
    ("不要情感", ("no_emotional_heavy", True)),
    ("情感重压", ("wants", "情感")),
    ("可接受凶手", ("can_be_killer", True)),
    ("可以凶手", ("can_be_killer", True)),
    ("接受凶手", ("can_be_killer", True)),
    ("想要凶手", ("wants_killer", True)),
    ("想玩凶手", ("wants_killer", True)),
    ("不要凶手", ("rejects_killer", True)),
    ("拒绝凶手", ("rejects_killer", True)),
    ("怕凶手", ("rejects_killer", True)),
    ("要凶手", ("wants_killer", True)),
    ("凶手", ("accepts", "凶手")),
    ("不要C位", ("no_lead", True)),
    ("拒绝C位", ("no_lead", True)),
    ("不C", ("no_lead", True)),
    ("想要C位", ("wants_lead", True)),
    ("想C", ("wants_lead", True)),
    ("要C位", ("wants_lead", True)),
]

def parse_player_preference(name: str, pref_text: str) -> Player:
    player = Player(name=name.strip())

    gender = parse_gender(name)
    if gender:
        player.gender = gender

    parts = [p.strip() for p in pref_text.replace("，", "/").replace("、", "/").replace(" ", "/").split("/") if p.strip()]

    for part in parts:
        matched = False
        sorted_kws = sorted(PREFERENCE_KEYWORDS, key=lambda x: -len(x[0]))
        for kw, (attr, val) in sorted_kws:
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
    if not line or line.startswith("#"):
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
        code=code, gender=gender, tags=tags,
        is_killer=is_killer, is_lead=is_lead,
        is_emotional_heavy=is_emotional_heavy,
        is_newbie_friendly=is_newbie_friendly, desc=desc,
    )

# ===================== 文件导入 =====================

def import_characters_txt(filepath: str) -> List[Character]:
    characters = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            c = parse_character(line)
            if c:
                characters.append(c)
    return characters

def import_characters_csv(filepath: str) -> List[Character]:
    characters = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row or row[0].strip().startswith("#"):
                continue
            line = " ".join(row)
            c = parse_character(line)
            if c:
                characters.append(c)
    return characters

def import_characters(filepath: str) -> List[Character]:
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".csv":
        return import_characters_csv(filepath)
    return import_characters_txt(filepath)

def import_players_txt(filepath: str) -> List[Player]:
    players = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if " " in line or "\t" in line:
                sep = "\t" if "\t" in line else " "
                parts = line.split(sep, 1)
                name = parts[0].strip()
                pref = parts[1].strip() if len(parts) > 1 else ""
            else:
                name = line
                pref = ""
            players.append(parse_player_preference(name, pref))
    return players

def import_players_csv(filepath: str) -> List[Player]:
    players = []
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row or row[0].strip().startswith("#"):
                continue
            name = row[0].strip()
            pref = row[1].strip() if len(row) > 1 else ""
            players.append(parse_player_preference(name, pref))
    return players

def import_players(filepath: str) -> List[Player]:
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".csv":
        return import_players_csv(filepath)
    return import_players_txt(filepath)

# ===================== 文件导出 =====================

def export_results(filepath: str, script_name: str,
                   characters: List[Character], players: List[Player],
                   plans: List[List[Assignment]], wechat_text: str,
                   summary_text: str = ""):
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f"剧本：{script_name}\n")
        f.write(f"角色数：{len(characters)}  玩家数：{len(players)}\n\n")

        f.write("【角色列表】\n")
        for c in characters:
            g = gender_display(c.gender)
            extras = []
            if c.is_killer: extras.append("凶手")
            if c.is_lead: extras.append("C位")
            if c.is_emotional_heavy: extras.append("情感重压")
            if c.is_newbie_friendly is True: extras.append("新手友好")
            if c.is_newbie_friendly is False: extras.append("非新手")
            extra_str = " ".join(extras)
            f.write(f"  [{g}] {c.code} {' '.join(c.tags)} {extra_str}\n")
        f.write("\n")

        f.write("【玩家偏好】\n")
        for p in players:
            f.write(f"  {format_player_summary(p)}\n")
        f.write("\n")

        for idx, plan in enumerate(plans, start=1):
            f.write(f"\n{'='*50}\n")
            f.write(f"  方案{idx}：{'主方案' if idx == 1 else f'备选{idx-1}'}\n")
            f.write(f"{'='*50}\n\n")
            for a in plan:
                q = quality_label(a.quality)
                f.write(f"{a.player.name} → {a.character.code}（{a.score:.0f}分 {q}）\n")
                if a.reasons:
                    f.write(f"  理由：{'; '.join(a.reasons)}\n")
                if a.conflicts:
                    f.write(f"  冲突：{'; '.join(a.conflicts)}\n")
                f.write("\n")

        if summary_text:
            f.write(f"\n{'='*50}\n")
            f.write("  整体分析\n")
            f.write(f"{'='*50}\n\n")
            f.write(summary_text)
            f.write("\n")

        f.write(f"\n{'='*50}\n")
        f.write("  微信群确认文案\n")
        f.write(f"{'='*50}\n\n")
        f.write(wechat_text)
        f.write("\n")

    return filepath

def export_input_template(filepath: str):
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("# 角色列表（每行一个，格式：角色代号 性别 标签...）\n")
        f.write("# 示例：\n")
        f.write("# 阿宁 女 推理 硬核 凶手 C位 非新手\n")
        f.write("# 慕白 男 推理 还原 新手友好\n")
        f.write("\n")
        f.write("# 玩家偏好（每行一个，格式：玩家名 偏好1/偏好2/...）\n")
        f.write("# 示例：\n")
        f.write("# 阿宁 想要推理/拒绝反串/可接受凶手\n")
        f.write("# 小周 新手/想轻松/不要情感重压\n")

# ===================== 输出格式化 =====================

def quality_label(q: str) -> str:
    return {"strong": "🟢强匹配", "ok": "🟡一般", "weak": "🟠勉强", "bad": "🔴冲突"}[q]

def format_player_summary(p: Player) -> str:
    info = []
    if p.gender:
        info.append(gender_display(p.gender))
    info.append("新手" if p.is_newbie else "老手")
    info.append("拒反串" if p.no_cross_play else "可反串")
    if p.want_relaxed: info.append("想轻松")
    if p.no_emotional_heavy: info.append("拒情感重压")
    if p.wants: info.append("想要:" + ",".join(p.wants))
    if p.rejects: info.append("拒绝:" + ",".join(p.rejects))
    if p.accepts: info.append("接受:" + ",".join(p.accepts))
    if p.wants_killer: info.append("要凶手")
    elif p.rejects_killer: info.append("拒凶手")
    elif p.can_be_killer: info.append("可凶手")
    else: info.append("凶手未表态")
    if p.wants_lead: info.append("要C位")
    elif p.no_lead: info.append("拒C位")
    return f"{p.name}: {' | '.join(info)}"

def generate_summary(assignments: List[Assignment], plan_name: str = "主方案") -> str:
    lines = []
    strong = [a for a in assignments if a.quality == "strong"]
    ok = [a for a in assignments if a.quality == "ok"]
    weak = [a for a in assignments if a.quality == "weak"]
    bad = [a for a in assignments if a.quality == "bad"]

    lines.append(f"📊 {plan_name}整体分析：")
    lines.append("")

    if strong:
        names = ", ".join(f"{a.player.name}→{a.character.code}({a.score:.0f})" for a in strong)
        lines.append(f"  🟢 强匹配（≥130分）：{names}")
    if ok:
        names = ", ".join(f"{a.player.name}→{a.character.code}({a.score:.0f})" for a in ok)
        lines.append(f"  🟡 一般匹配（100-129分）：{names}")
    if weak:
        names = ", ".join(f"{a.player.name}→{a.character.code}({a.score:.0f})" for a in weak)
        lines.append(f"  🟠 勉强安排（70-99分）：{names}")
    if bad:
        names = ", ".join(f"{a.player.name}→{a.character.code}({a.score:.0f})" for a in bad)
        lines.append(f"  🔴 存在冲突（<70分）：{names}")

    dm_confirm = []
    for a in assignments:
        if a.conflicts:
            dm_confirm.append(f"{a.player.name}（{'; '.join(a.conflicts)}）")
    if dm_confirm:
        lines.append("")
        lines.append(f"  ⚠️ 需DM人工确认：{', '.join(dm_confirm)}")
    else:
        lines.append("")
        lines.append("  ✅ 无需额外确认，方案可直接执行")

    total = sum(a.score for a in assignments)
    lines.append(f"\n  方案总分：{total:.0f}  人均：{total/len(assignments):.0f}")

    return "\n".join(lines)

def diff_plans(main: List[Assignment], alt: List[Assignment], alt_name: str = "备选") -> str:
    main_map = {a.player.name: a.character.code for a in main}
    alt_map = {a.player.name: a.character.code for a in alt}
    changed = []
    for name in main_map:
        if name in alt_map and main_map[name] != alt_map[name]:
            changed.append(f"{name}: {main_map[name]}→{alt_map[name]}")
    if not changed:
        return f"  🔄 与主方案相比：无变化"
    return f"  🔄 与主方案相比变更：{', '.join(changed)}"

def print_plan(assignments: List[Assignment], plan_name: str = "主方案",
               main_plan: Optional[List[Assignment]] = None):
    print(f"\n{'='*50}")
    print(f"  🎭 {plan_name}")
    print(f"{'='*50}")

    total_score = sum(a.score for a in assignments)
    has_conflict = any(a.conflicts for a in assignments)

    for a in assignments:
        q = quality_label(a.quality)
        status = "⚠️ " if a.conflicts else "✅"
        print(f"\n{status} {a.player.name} → 角色【{a.character.code}】 {q}")
        print(f"   匹配分：{a.score:.0f} / 性别：{gender_display(a.character.gender)}")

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

    summary = generate_summary(assignments, plan_name)
    print(f"\n{summary}")

    if main_plan is not None:
        diff = diff_plans(main_plan, assignments, plan_name)
        print(f"\n{diff}")

def print_all_plans(plans: List[List[Assignment]]):
    if not plans:
        print("❌ 没有找到可行的分配方案")
        return

    print_plan(plans[0], "主方案（推荐）")

    for i, plan in enumerate(plans[1:], start=2):
        print_plan(plan, f"备选方案 {i-1}", main_plan=plans[0])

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
            hints.append(gender_display(char.gender))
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

# ===================== 角色显示 =====================

def print_character_list(characters: List[Character]):
    for c in characters:
        g = gender_display(c.gender)
        extra = []
        if c.is_killer: extra.append("🔪凶手")
        if c.is_lead: extra.append("⭐C位")
        if c.is_emotional_heavy: extra.append("💧情感重")
        if c.is_newbie_friendly is False: extra.append("⚠️非新手友好")
        if c.is_newbie_friendly is True: extra.append("👶新手友好")
        print(f"   [{g}] {c.code} - {' '.join(c.tags)} {' '.join(extra)}")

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
    轻量分角助手 · 命令行版 v2
"""

def input_with_default(prompt: str, default: str = "") -> str:
    if default:
        result = input(f"{prompt}（回车默认: {default}）: ").strip()
        return result if result else default
    return input(prompt + ": ").strip()

def build_characters_interactive() -> List[Character]:
    print("🎭 录入角色信息")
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
    return characters

def build_players_interactive(count: int) -> List[Player]:
    print(f"\n👥 录入玩家偏好（共 {count} 人）")
    print("   格式：玩家名 偏好1/偏好2/偏好3...")
    print("   支持：想要X、不要X、新手、拒绝反串、可接受凶手、想轻松、不要情感重压 等")
    print("   示例：阿宁 想要推理/拒绝反串/可接受凶手")
    print()

    players = []
    for i in range(count):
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
            players.append(parse_player_preference(name, pref))
            break
        if len(players) >= count:
            break
    return players

def swap_mode(plans: List[List[Assignment]], characters: List[Character],
              players: List[Player], script_name: str):
    if not plans:
        print("❌ 当前没有方案可调整")
        return plans, players

    current_plan = plans[0]
    print(f"\n{'='*50}")
    print("  🔄 临时换人 / 鸽车模式")
    print(f"{'='*50}")
    print("  当前分配：")
    for a in current_plan:
        q = quality_label(a.quality)
        print(f"    {a.player.name} → {a.character.code} {q}")
    print()
    print("  命令：")
    print("    remove 玩家名    — 鸽车（移除玩家）")
    print("    add 玩家名 偏好  — 补位（新增玩家）")
    print("    swap 玩家名 偏好 — 换人（替换某玩家偏好）")
    print("    done             — 完成调整，重新生成方案")
    print("    cancel           — 取消，回到原方案")
    print()

    new_players = list(players)
    new_chars = list(characters)
    changed = True

    while changed:
        changed = False
        cmd = input("  > ").strip()
        if not cmd:
            continue

        if cmd.lower() == "done":
            break
        if cmd.lower() == "cancel":
            print("  ↩️ 取消调整，保持原方案")
            return plans, players

        parts = cmd.split(None, 1)
        action = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if action == "remove":
            target = arg
            found = None
            for i, p in enumerate(new_players):
                if p.name == target:
                    found = i
                    break
            if found is not None:
                removed = new_players.pop(found)
                print(f"  🚪 {removed.name} 已退出")
                changed = True
            else:
                print(f"  ⚠️ 未找到玩家：{target}")

        elif action == "add":
            if not arg:
                print("  ⚠️ 格式：add 玩家名 偏好1/偏好2/...")
                continue
            if " " in arg:
                pname, ppref = arg.split(" ", 1)
            else:
                pname = arg
                ppref = ""
            new_player = parse_player_preference(pname, ppref)
            new_players.append(new_player)
            print(f"  🆕 {new_player.name} 已加入：{format_player_summary(new_player)}")
            changed = True

        elif action == "swap":
            if not arg:
                print("  ⚠️ 格式：swap 玩家名 新偏好")
                continue
            if " " in arg:
                pname, ppref = arg.split(" ", 1)
            else:
                pname = arg
                ppref = ""
            found = None
            for i, p in enumerate(new_players):
                if p.name == pname:
                    found = i
                    break
            if found is not None:
                new_player = parse_player_preference(pname, ppref)
                new_players[found] = new_player
                print(f"  🔄 {pname} 偏好已更新：{format_player_summary(new_player)}")
                changed = True
            else:
                print(f"  ⚠️ 未找到玩家：{pname}，使用add新增")
        else:
            print("  ⚠️ 未知命令，输入 remove/add/swap/done/cancel")

    if len(new_players) > len(new_chars):
        print(f"❌ 玩家({len(new_players)})超过角色({len(new_chars)})，无法分配")
        return plans, players

    fixed = {}
    used_chars = set()
    current_map = {a.player.name: a.character.code for a in current_plan}
    new_player_names = {p.name for p in new_players}

    for p in new_players:
        if p.name in current_map and p.name in new_player_names:
            old_char_code = current_map[p.name]
            for j, c in enumerate(new_chars):
                if c.code == old_char_code and j not in used_chars:
                    old_p = None
                    for op in players:
                        if op.name == p.name:
                            old_p = op
                            break
                    if old_p and same_preference(old_p, p):
                        pi = new_players.index(p)
                        fixed[pi] = j
                        used_chars.add(j)
                    break

    print(f"\n🔄 正在重新匹配（{len(fixed)} 人保持原角色）...")
    try:
        new_plans = find_best_assignments(new_players, new_chars, top_n=3, fixed=fixed if fixed else None)
    except ValueError as e:
        print(f"❌ {e}")
        return plans, players

    if not new_plans:
        print("❌ 无法找到可行方案")
        return plans, players

    print_all_plans(new_plans)

    wechat_text = generate_wechat_text(new_plans[0], script_name)
    print(f"\n{'='*50}")
    print("  💬 更新后微信群确认文案")
    print(f"{'='*50}")
    print()
    print(wechat_text)

    confirm = input_with_default("\n  采用新方案？(y/n)", "y")
    if confirm.lower() in ("y", "yes", "是"):
        print("  ✅ 已采用新方案")
        return new_plans, new_players
    else:
        print("  ↩️ 保持原方案")
        return plans, players

def same_preference(p1: Player, p2: Player) -> bool:
    return (p1.wants == p2.wants and p1.rejects == p2.rejects and
            p1.accepts == p2.accepts and p1.is_newbie == p2.is_newbie and
            p1.no_cross_play == p2.no_cross_play and p1.want_relaxed == p2.want_relaxed and
            p1.no_emotional_heavy == p2.no_emotional_heavy and
            p1.can_be_killer == p2.can_be_killer and p1.wants_killer == p2.wants_killer and
            p1.rejects_killer == p2.rejects_killer and
            p1.wants_lead == p2.wants_lead and p1.no_lead == p2.no_lead)

def interactive_mode():
    print(BANNER)
    print("  面向 DM / 车头 / 剧本杀群管理员")
    print("  输入数据 → 智能匹配 → 一键复制微信群文案")
    print()

    script_name = input_with_default("📝 剧本名称（可选）", "未命名剧本")
    print()

    characters = []
    players = []

    load_data = input_with_default("📂 是否从文件导入数据？(y/n)", "n")
    if load_data.lower() in ("y", "yes", "是"):
        print("  支持格式：txt（每行一条）或 csv（逗号分隔）")
        char_file = input("  角色文件路径（留空跳过）: ").strip().strip('"')
        if char_file and os.path.isfile(char_file):
            try:
                characters = import_characters(char_file)
                print(f"  ✅ 已导入 {len(characters)} 个角色")
            except Exception as e:
                print(f"  ❌ 导入失败：{e}")

        player_file = input("  玩家文件路径（留空跳过）: ").strip().strip('"')
        if player_file and os.path.isfile(player_file):
            try:
                players = import_players(player_file)
                print(f"  ✅ 已导入 {len(players)} 位玩家")
            except Exception as e:
                print(f"  ❌ 导入失败：{e}")

        if not characters:
            print("\n  角色未导入，转入手动录入")
            characters = build_characters_interactive()

        if not players:
            print(f"\n  玩家未导入，转入手动录入（需 {len(characters)} 人）")
            players = build_players_interactive(len(characters))
    else:
        characters = build_characters_interactive()
        if not characters:
            print("❌ 至少需要录入一个角色")
            return
        players = build_players_interactive(len(characters))

    if not characters:
        print("❌ 至少需要录入一个角色")
        return

    if len(players) < len(characters):
        print(f"\n⚠️ 只录入了 {len(players)} 位玩家，角色有 {len(characters)} 个")
        print("   将按现有玩家分配，剩余角色留空")

    print(f"\n✅ 已录入 {len(characters)} 个角色：")
    print_character_list(characters)

    print(f"\n✅ 已录入 {len(players)} 位玩家：")
    for p in players:
        print(f"   {format_player_summary(p)}")

    print("\n🔄 正在匹配最优分配方案...")
    try:
        plans = find_best_assignments(players, characters, top_n=3)
    except ValueError as e:
        print(f"❌ {e}")
        return

    print_all_plans(plans)

    wechat_text = generate_wechat_text(plans[0], script_name)
    print(f"\n{'='*50}")
    print("  💬 微信群分角确认文案（可直接复制）")
    print(f"{'='*50}")
    print()
    print(wechat_text)

    while True:
        print(f"\n{'='*50}")
        print("  🛠️ 后续操作")
        print(f"{'='*50}")
        print("  1 - 临时换人/鸽车")
        print("  2 - 保存结果到文件")
        print("  3 - 导出角色/玩家模板")
        print("  0 - 完成退出")
        print()

        choice = input_with_default("选择操作", "0")

        if choice == "1":
            plans, players = swap_mode(plans, characters, players, script_name)

        elif choice == "2":
            filename = input_with_default("💾 保存文件名", f"分角结果_{script_name}.txt")
            main_summary = generate_summary(plans[0], "主方案")
            export_results(filename, script_name, characters, players, plans,
                           generate_wechat_text(plans[0], script_name), main_summary)
            print(f"✅ 已保存到 {filename}")

        elif choice == "3":
            tpl_file = input_with_default("📄 模板文件名", f"模板_{script_name}.txt")
            export_input_template(tpl_file)
            print(f"✅ 模板已导出到 {tpl_file}")
            print("  填写后可用文件导入功能加载")

        elif choice == "0":
            break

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
        "小周 新手/想轻松/不要情感重压/不要凶手",
        "老王 老手/想要推理/想玩凶手/拒绝反串",
        "丽丽 想要情感/喜欢沉浸/可反串/拒绝凶手",
        "大飞 欢乐/机制/不玩情感",
        "小美 新手/想轻松/想要治愈",
    ]
}

def demo_mode():
    print(BANNER)
    print("  🎮 演示模式 - 使用示例剧本《雾夜推理社》")
    print()

    characters = [parse_character(line) for line in SAMPLE_SCRIPT["characters"]]
    characters = [c for c in characters if c]

    players = []
    for line in SAMPLE_SCRIPT["players"]:
        name, pref = line.split(" ", 1)
        players.append(parse_player_preference(name, pref))

    print("🎭 角色列表：")
    print_character_list(characters)

    print("\n👥 玩家列表：")
    for p in players:
        print(f"   {format_player_summary(p)}")

    print("\n🔄 正在匹配最优分配方案...")
    plans = find_best_assignments(players, characters, top_n=3)

    print_all_plans(plans)

    wechat_text = generate_wechat_text(plans[0], SAMPLE_SCRIPT["name"])
    print(f"\n{'='*50}")
    print("  💬 微信群分角确认文案（可直接复制）")
    print(f"{'='*50}")
    print()
    print(wechat_text)

    print(f"\n{'='*50}")
    print("  💾 演示：导出结果到文件")
    print(f"{'='*50}")
    demo_file = f"分角结果_{SAMPLE_SCRIPT['name']}_demo.txt"
    main_summary = generate_summary(plans[0], "主方案")
    export_results(demo_file, SAMPLE_SCRIPT["name"], characters, players, plans, wechat_text, main_summary)
    print(f"  ✅ 已导出到 {demo_file}")

    print(f"\n{'='*50}")
    print("  💾 演示：导出输入模板")
    print(f"{'='*50}")
    tpl_file = f"模板_{SAMPLE_SCRIPT['name']}_demo.txt"
    export_input_template(tpl_file)
    print(f"  ✅ 模板已导出到 {tpl_file}")

    print("\n💡 提示：")
    print("  python fenjiao.py          交互模式（支持文件导入/换人）")
    print("  python fenjiao.py --demo   演示模式")
    print("  python fenjiao.py --help   帮助")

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
            print()
            print("文件格式：")
            print("  角色文件（txt/csv）：每行一个角色，格式：角色代号 性别 标签...")
            print("  玩家文件（txt/csv）：每行一个玩家，格式：玩家名 偏好1/偏好2/...")
            print("  # 开头的行为注释")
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
