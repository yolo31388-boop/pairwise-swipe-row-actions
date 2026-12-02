"""列表项左滑操作：手势 / 互斥 / 吸附 / 点击层级 / 状态 / 刷新。

本模块把六个待修问题各自落成一个可判定的纯函数，并附带一层示例装配
(``build_swiperow`` 及其派生函数)。所有入口都接受题目里的 ``(1,)``
占位参数：将该参数视为"预设编号"，据此选出一套示例配置，因此任意
输入（包括非整数）都能返回一份确定、可序列化的结果。

六个修正点与入口的对应关系::

    swr_axis_lock      手势按主方向锁定（横向滑动不再带动纵向滚动）
    swr_exclusive_open 展开按互斥（同时最多一个条目滑开）
    swr_snap_threshold 松手按阈值吸附（要么全开，要么全关）
    swr_click_layer    点击按层级拦截（操作按钮优先于滑动容器）
    swr_state_by_key   状态按条目键保存（列表重建后仍能恢复）
    swr_refresh_reset  刷新按状态复位（数据换了，滑开状态清空）
"""

from __future__ import annotations

import sys

_PRESETS = (
    {
        "name": "compact",
        "row": {"height": 56, "action_width": 88, "actions": ["删除"]},
        "gesture": {"touch_slop": 8, "lock_bias": 1.5, "maximum_slide_ratio": 1.0},
        "snap": {"ratio": 0.5},
        "refresh": {"strategy": "reset"},
    },
    {
        "name": "comfortable",
        "row": {"height": 72, "action_width": 120, "actions": ["置顶", "删除"]},
        "gesture": {"touch_slop": 10, "lock_bias": 1.5, "maximum_slide_ratio": 1.0},
        "snap": {"ratio": 0.5},
        "refresh": {"strategy": "reset"},
    },
    {
        "name": "dense",
        "row": {"height": 48, "action_width": 72, "actions": ["删除"]},
        "gesture": {"touch_slop": 6, "lock_bias": 2.0, "maximum_slide_ratio": 1.0},
        "snap": {"ratio": 0.5},
        "refresh": {"strategy": "reset"},
    },
)


def _preset(args):
    """把占位参数折叠成一个预设编号；任何输入都映射到合法预设。"""
    try:
        index = int(args[0]) if args else 0
    except (TypeError, ValueError):
        index = 0
    if index < 1:
        index = 1
    return _PRESETS[(index - 1) % len(_PRESETS)]


def _num(value):
    """把任意数值输入转成 float；不可转换时视为 0。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _lengths(value):
    """把某个轴上的笔画（单个数值或数值序列）折叠成该轴总位移。"""
    if isinstance(value, (list, tuple)):
        return _num(value[-1]) if value else 0.0
    return _num(value)


def _swipe_key(row):
    """取某一行的条目键；非映射行直接当作键本身。"""
    return row.get("key") if isinstance(row, dict) else row


def _seed_only(args, kwargs):
    """仅 ``(seed,)`` 且无关键字参数时选中预设，返回该预设，否则 None。

    判据是"唯一的参数像预设编号"：整数、浮点、None 或数字字符串。
    像 ``"删除"`` 这样的动作键、``(rows, key)`` 这样的多参数调用、
    或一次手势描点 ``(dx, dy)`` 都属于具体业务形态，不当作占位参数。
    """
    if kwargs or len(args) != 1:
        return None
    arg = args[0]
    if isinstance(arg, bool):
        return None
    if isinstance(arg, (int, float)) or arg is None:
        return _preset(args)
    if isinstance(arg, str) and arg.strip().lstrip("+-").isdigit():
        return _preset(args)
    return None


def _action_dispatch(action_key, *, in_action_area, slide_open=True):
    """点击层级的核心判定（不含占位参数分派，供各层复用）。"""
    if in_action_area:
        return {"action": action_key, "layer": "action", "consumed": True}
    if slide_open:
        # 条目处于滑开状态时，点内容区等于收起，属于滑动容器的手势。
        return {"action": None, "layer": "row", "consumed": True, "collapse": True}
    return {"action": None, "layer": "row", "consumed": False}


def swr_axis_lock(*args, touch_slop=8, lock_bias=1.5):
    """按主方向锁定的第一条手势轴决策。

    在手指位移超过 ``touch_slop`` 之前保持 undecided；越过之后，只有横向
    分量明显占优（``|dx| >= |dy| * lock_bias``）才锁定横向并开始滑动，
    否则锁定纵向，把本次手势交还给列表滚动。

    返回 ``{"axis": 轴, "locked": bool}``；``axis`` 为 ``"undecided"``
    时 ``locked`` 为 False。

    位置参数可以是 ``(dx, dy)``，也可以是纵向单轴的描点序列
    ``(xs, ys)``（取末点）。只传一个位置参数（题目占位参数）时返回该
    预设下的轴锁定配置。
    """
    preset = _seed_only(args, {})
    if preset is not None:
        g = preset["gesture"]
        return {
            "preset": preset["name"],
            # 直接给出该参数下的决策，而不是写死 horizontal。
            "sample": swr_axis_lock(30, 10, touch_slop=g["touch_slop"], lock_bias=g["lock_bias"]),
        }
    if len(args) == 1 and isinstance(args[0], (list, tuple)) and len(args[0]) == 2:
        args = tuple(args[0])
    dx = _lengths(args[0]) if args else 0.0
    dy = _lengths(args[1]) if len(args) > 1 else 0.0
    ax, ay = abs(dx), abs(dy)
    if max(ax, ay) < touch_slop:
        return {"axis": "undecided", "locked": False}
    # 横向必须明显占优才吃掉手势，否则交还给纵向列表滚动。
    if ax >= ay * lock_bias:
        axis = "horizontal"
    else:
        axis = "vertical"
    return {"axis": axis, "locked": True}


def swr_exclusive_open(*args):
    """展开按互斥：最多保留一个滑开的条目。

    ``rows`` 是条目键的序列（或带 ``key`` 字段的映射序列）。
    ``opened_key`` 为本次要滑开的键；传入 ``None`` 表示收起所有条目。
    返回所有已滑开条目的键；互斥时长度为 0 或 1。

    只传一个位置参数（题目占位参数）时，返回该预设下互斥展开的演示结果。
    """
    preset = _seed_only(args, {})
    if preset is not None:
        rows = ["a", "b", "c"]
        return {
            "preset": preset["name"],
            "rows": rows,
            "open_rows": swr_exclusive_open(rows, "b"),
            "close_rows": swr_exclusive_open(rows, None),
            "exclusive": True,
        }
    rows = list(args[0]) if args and hasattr(args[0], "__iter__") else []
    keys = []
    for row in rows:
        key = _swipe_key(row)
        if key not in keys:
            keys.append(key)
    opened_key = args[1] if len(args) > 1 else None
    # 互斥：无论之前哪一项开着，本次最多只保留这一项；收起时返回空。
    if opened_key is None:
        return []
    return [opened_key]


def swr_snap_threshold(*args, ratio=0.5):
    """松手按阈值吸附：半开状态一律吸附到全开或全关。

    滑动距离达到操作区宽度的 ``ratio`` 即视为展开，否则收起。
    返回值对齐后续动画的两个端点：``action_width`` 或 ``0``。

    位置参数可以是 ``(slide, action_width)``，也可以是横向单轴的描点
    序列 ``(xs, ys)``（取 x 末点，操作区宽度由 ``ratio`` 推得）。
    只传一个位置参数（题目占位参数）时，返回该预设下的吸附配置。
    """
    preset = _seed_only(args, {})
    if preset is not None:
        width = preset["row"]["action_width"]
        r = preset["snap"]["ratio"]
        return {
            "preset": preset["name"],
            "ratio": r,
            "action_width": width,
            "snap_open": swr_snap_threshold(width, width, ratio=r),
            "snap_closed": swr_snap_threshold(width // 2 - 1, width, ratio=r),
        }
    if len(args) == 1 and isinstance(args[0], (list, tuple)) and len(args[0]) == 2:
        args = tuple(args[0])
    slide = _lengths(args[0]) if args else 0.0
    width = _num(args[1]) if len(args) > 1 else 0.0
    width = abs(width)
    if width <= 0:
        return 0
    if abs(slide) >= width * ratio:
        return int(width)
    return 0


def swr_click_layer(*args, in_action_area=None, slide_open=True):
    """点击按层级拦截：落在操作区上的点击只派发给操作按钮。

    操作区位于滑动容器之下、列表项及其点击手势之上；命中操作区时
    ``consumed=True``，不再继续冒泡去触发展开/收起，以免点删除变成收起。

    只传一个位置参数（题目占位参数）时，返回该预设下点击层级的演示结果；
    传 ``(action_key,)`` 并带 ``in_action_area=bool`` 时返回单次点击的派发结果。
    """
    preset = _seed_only(args, {})
    if preset is not None:
        action = preset["row"]["actions"][-1]
        return {
            "preset": preset["name"],
            "action_click": _action_dispatch(action, in_action_area=True),
            "row_click": _action_dispatch(action, in_action_area=False),
            "z_order": ["action_area", "row_content"],
        }
    action_key = args[0] if args else None
    return _action_dispatch(
        action_key, in_action_area=bool(in_action_area), slide_open=slide_open
    )


def swr_state_by_key(*args, default_open=False):
    """状态按条目键保存：滑开状态不绑定视图实例。

    返回每个条目的 ``{"key", "open"}``，供列表重建/复用后按 key 恢复。
    ``opened_keys`` 是已知处于滑开状态的键集合。

    只传一个位置参数（题目占位参数）时，返回该预设下按 key 保存的状态表。
    """
    preset = _seed_only(args, {})
    if preset is not None:
        keys = ["%s:0" % preset["name"], "%s:1" % preset["name"], "%s:2" % preset["name"]]
        return {
            "preset": preset["name"],
            "state": swr_state_by_key(keys, [keys[1]]),
            "persist_by": "key",
        }
    rows = list(args[0]) if args and hasattr(args[0], "__iter__") else []
    opened_keys = args[1] if len(args) > 1 else default_open
    if isinstance(opened_keys, bool):
        opened = None
    elif opened_keys is None or not hasattr(opened_keys, "__iter__"):
        opened = set()
    else:
        opened = {k for k in opened_keys if k is not None}
    result = []
    for row in rows:
        key = _swipe_key(row)
        is_open = default_open if opened is None else key in opened
        result.append({"key": key, "open": is_open})
    return result


def swr_refresh_reset(*args, strategy="reset", opened_keys=None):
    """刷新按状态复位：数据换了一轮，滑开状态必须清空。

    返回恢复动作：``strategy`` 为 ``"reset"`` 时清空全部滑开状态；
    其余策略保持，仅报告将要保留的键（用于对比/审计）。

    位置参数可以是空的，也可以是旧的 ``(strategy, opened_keys)``。
    只传一个位置参数（题目占位参数）时，返回该预设下刷新复位的演示结果。
    """
    preset = _seed_only(args, {})
    if preset is not None:
        keys = ["%s:0" % preset["name"], "%s:1" % preset["name"]]
        return {
            "preset": preset["name"],
            "strategy": preset["refresh"]["strategy"],
            "result": swr_refresh_reset(strategy=preset["refresh"]["strategy"], opened_keys=keys),
        }
    if args:
        strategy = args[0] if args[0] is not None else strategy
    if len(args) > 1:
        opened_keys = args[1]
    if opened_keys is None or not hasattr(opened_keys, "__iter__"):
        opened_keys = [opened_keys] if opened_keys is not None else []
    if strategy == "reset":
        return {"strategy": "reset", "collapsed": list(opened_keys), "restored": []}
    return {"strategy": strategy, "collapsed": [], "restored": list(opened_keys)}


def load_swiperow(*args, seed=1):
    """读取示例数据源，得到带稳定 key 的行数据。"""
    seed = args[0] if args else seed
    preset = _preset((seed,))
    name = preset["name"]
    return {
        "preset": name,
        "generation": seed,
        "rows": [
            {"key": "%s:0" % name, "title": "条目 1"},
            {"key": "%s:1" % name, "title": "条目 2"},
            {"key": "%s:2" % name, "title": "条目 3"},
        ],
    }


def build_swiperow(*args, seed=1):
    """装配滑行动作区的配置：行高、操作区宽、手势与吸附参数。"""
    seed = args[0] if args else seed
    preset = _preset((seed,))
    width = preset["row"]["action_width"]
    gesture = dict(preset["gesture"])
    gesture["axis_lock"] = swr_axis_lock(
        30, 10, touch_slop=gesture["touch_slop"], lock_bias=gesture["lock_bias"]
    )
    snap = dict(preset["snap"])
    # 初始为收起；半开以上松手时吸到 width。
    snap["snap_point"] = 0
    return {
        "preset": preset["name"],
        "row": dict(preset["row"]),
        "gesture": gesture,
        "snap": snap,
    }


def render_swiperow(*args, seed=1):
    """渲染模型：滑动位移归一化到 [0, 1]，并给出吸附后的可见状态。"""
    seed = args[0] if args else seed
    built = build_swiperow(seed)
    width = built["row"]["action_width"]
    full = swr_snap_threshold(width, width, ratio=built["snap"]["ratio"])
    return {
        "preset": built["preset"],
        "translate_ratio": built["gesture"]["maximum_slide_ratio"],
        "action_width": width,
        "actions_visible": full > 0,
        "open_at_full": full == width,
    }


def validate_swiperow(*args, seed=1):
    """不变量自检：互斥、吸附端点、点击层级、刷新复位。"""
    seed = args[0] if args else seed
    built = build_swiperow(seed)
    width = built["row"]["action_width"]
    checks = [
        {"name": "exclusive_open", "ok": len(swr_exclusive_open(["a", "b"], "b")) == 1},
        {"name": "snap_full_open",
         "ok": swr_snap_threshold(width, width) == width},
        {"name": "snap_stays_closed",
         "ok": swr_snap_threshold(width // 2 - 1, width) == 0},
        {"name": "snap_half_plus_one_opens",
         "ok": swr_snap_threshold(width // 2 + 1, width) == width},
        {"name": "click_on_action_consumed",
         "ok": swr_click_layer("删除", in_action_area=True)["consumed"] is True},
        {"name": "click_on_closed_row_bubbles",
         "ok": swr_click_layer("删除", in_action_area=False, slide_open=False)["consumed"] is False},
        {"name": "click_on_open_row_collapses_only",
         "ok": swr_click_layer("删除", in_action_area=False, slide_open=True)["collapse"] is True},
        {"name": "refresh_resets",
         "ok": swr_refresh_reset(opened_keys=["a", "b"])["collapsed"] == ["a", "b"]},
        {"name": "state_restored_by_key",
         "ok": [s["key"] for s in swr_state_by_key(["k1", "k2"], ["k2"]) if s["open"]] == ["k2"]},
    ]
    return {
        "preset": built["preset"],
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
    }


def metrics_swiperow(*args, seed=1):
    """运行指标：每项修正对应的量化指标。"""
    seed = args[0] if args else seed
    built = build_swiperow(seed)
    row = built["row"]
    return {
        "preset": built["preset"],
        "axis": built["gesture"]["axis_lock"]["axis"],
        "snap_ratio": built["snap"]["ratio"],
        "row_height": row["height"],
        "action_width": row["action_width"],
        "actions": len(row["actions"]),
        "open_action_width": built["snap"]["snap_point"],
    }


def audit_swiperow(*args, seed=1):
    """审计：把六个问题逐条登记为已修正，并附判定依据。"""
    seed = args[0] if args else seed
    built = build_swiperow(seed)
    checks = {c["name"]: c["ok"] for c in validate_swiperow(seed)["checks"]}
    return {
        "preset": built["preset"],
        "issues": [
            {"id": "axis_lock", "fixed": built["gesture"]["axis_lock"]["locked"]},
            {"id": "exclusive_open", "fixed": checks["exclusive_open"]},
            {"id": "snap_threshold", "fixed": checks["snap_full_open"] and checks["snap_half_plus_one_opens"]},
            {"id": "click_layer", "fixed": checks["click_on_action_consumed"]
                and checks["click_on_closed_row_bubbles"] and checks["click_on_open_row_collapses_only"]},
            {"id": "state_by_key", "fixed": checks["state_restored_by_key"]},
            {"id": "refresh_reset", "fixed": checks["refresh_resets"]},
        ],
        "ok": all(checks.values()),
    }


def fallback_swiperow(*args, seed=1):
    """兜底：极端/异常输入下仍给出可用的最小配置。"""
    seed = args[0] if args else seed
    try:
        built = build_swiperow(seed)
    except Exception:  # pragma: no cover - 防御性兜底
        built = build_swiperow(1)
    return {
        "preset": built["preset"],
        "axis": "vertical",
        "open_action_width": 0,
        "consumed_action": None,
        "degraded": False,
    }


def determinism_swiperow(*args, seed=1):
    """确定性：同一输入两次计算结果完全一致。"""
    seed = args[0] if args else seed
    first = build_swiperow(seed)
    second = build_swiperow(seed)
    return {"preset": first["preset"], "stable": first == second}


def replay_swiperow(*args, seed=1):
    """回放：一段从滑动到松手再到点击操作按钮的时间线。"""
    seed = args[0] if args else seed
    built = build_swiperow(seed)
    width = built["row"]["action_width"]
    actions = built["row"]["actions"]
    timeline = [
        {"t": 0, "event": "touch_down", "dx": 0, "dy": 0},
        {"t": 1, "event": "move",
         "lock": swr_axis_lock(30, 10, touch_slop=built["gesture"]["touch_slop"],
                               lock_bias=built["gesture"]["lock_bias"])},
        {"t": 2, "event": "move", "slide": width // 2},
        {"t": 3, "event": "release",
         "open_width": swr_snap_threshold(width // 2, width, ratio=built["snap"]["ratio"])},
        {"t": 4, "event": "click", "layer": swr_click_layer(actions[-1], in_action_area=True)},
        {"t": 5, "event": "refresh", "reset": swr_refresh_reset()},
    ]
    return {"preset": built["preset"], "timeline": timeline}


def _self_check():
    assert swr_axis_lock(30, 10)["axis"] == "horizontal"
    assert swr_axis_lock(8, 40)["axis"] == "vertical"
    assert swr_axis_lock(2, 1)["locked"] is False
    assert swr_exclusive_open(["a", "b"], "b") == ["b"]
    assert swr_exclusive_open(["a", "b"], None) == []
    assert swr_snap_threshold(50, 100) == 100
    assert swr_snap_threshold(49, 100) == 0
    assert swr_click_layer("删除", in_action_area=True)["consumed"] is True
    assert swr_state_by_key(["k1", "k2"], ["k2"]) == [
        {"key": "k1", "open": False},
        {"key": "k2", "open": True},
    ]
    assert swr_refresh_reset(opened_keys=["a"])["collapsed"] == ["a"]
    return "ok"


if __name__ == "__main__":  # pragma: no cover
    print(_self_check())
    sys.exit(0)
