"""Executive chart generation for the Monthly GCP Achievement Report.

Uses headless Matplotlib (``Agg`` backend) at 200 DPI with a cohesive modern
corporate color palette and safe CJK font detection so localized labels never
render tofu boxes (``□□□``).
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.font_manager as fm  # noqa: E402
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from agent.schemas import (  # noqa: E402
    EosResourceItem,
    GcpSupportTicketItem,
    InternalTicketItem,
    MonthlyReportPayload,
    OptimizationRecommendation,
)

# ---------------------------------------------------------------------------
# Modern Corporate Palette & Rendering Constants
# ---------------------------------------------------------------------------
DPI = 200

PALETTE = {
    "navy": "#0F172A",
    "blue": "#2563EB",
    "sky": "#0284C7",
    "teal": "#0D9488",
    "emerald": "#059669",
    "amber": "#D97706",
    "orange": "#EA580C",
    "coral": "#DC2626",
    "indigo": "#4F46E5",
    "slate": "#475569",
    "muted": "#64748B",
    "border": "#CBD5E1",
    "grid": "#E2E8F0",
    "surface": "#F8FAFC",
    "white": "#FFFFFF",
}

ACTION_COLORS = {
    "provision": PALETTE["blue"],
    "modify": PALETTE["teal"],
    "decommission": PALETTE["coral"],
    "access": PALETTE["amber"],
    "firewall": PALETTE["indigo"],
    "quota": PALETTE["sky"],
}

SEVERITY_COLORS = {
    "P1": PALETTE["coral"],
    "P2": PALETTE["orange"],
    "P3": PALETTE["blue"],
    "P4": PALETTE["slate"],
}

STATUS_COLORS = {
    "resolved": PALETTE["teal"],
    "in_progress": PALETTE["blue"],
    "waiting_on_customer": PALETTE["amber"],
    "open": PALETTE["coral"],
}

PRIORITY_COLORS = {
    "P1": PALETTE["navy"],
    "P2": PALETTE["blue"],
    "P3": PALETTE["teal"],
}

# Candidate CJK fonts ordered by visual quality on macOS / Linux / Windows
_CJK_FONT_CANDIDATES: dict[str, list[str]] = {
    "zh-TW": [
        "PingFang TC",
        "Heiti TC",
        "Songti TC",
        "Noto Sans CJK TC",
        "Noto Sans TC",
        "Microsoft JhengHei",
        "Arial Unicode MS",
    ],
    "zh-CN": [
        "PingFang SC",
        "Heiti SC",
        "Hiragino Sans GB",
        "Songti SC",
        "Noto Sans CJK SC",
        "Noto Sans SC",
        "Microsoft YaHei",
        "Arial Unicode MS",
    ],
}

_CHART_STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "tickets_title": "Internal Cloud Tickets by Team & Action Type",
        "tickets_xlabel": "Number of Tickets",
        "tickets_empty": "No internal tickets recorded for this period",
        "action_provision": "Provision",
        "action_modify": "Modify",
        "action_decommission": "Decommission",
        "action_access": "IAM / Access",
        "action_firewall": "Firewall",
        "action_quota": "Quota",
        "support_title": "GCP Support Cases: Severity & Resolution Status",
        "support_sev_title": "By Severity (P1–P4)",
        "support_status_title": "By Resolution Status",
        "support_cases_label": "Cases",
        "support_xlabel": "Case Count",
        "support_empty": "No GCP support cases recorded for this period",
        "status_resolved": "Resolved",
        "status_in_progress": "In Progress",
        "status_waiting_on_customer": "Waiting on Customer",
        "status_open": "Open",
        "eos_title": "End-of-Support (EOS) Resource Risk Timeline",
        "eos_xlabel": "Days Relative to EOS Date (Negative = Past EOS)",
        "eos_today": "EOS Threshold (0d)",
        "eos_past": "Past EOS",
        "eos_crit": "<= 30d Left",
        "eos_warn": "31–90d Left",
        "eos_ok": "> 90d Left",
        "eos_past_suffix": "d past",
        "eos_left_suffix": "d left",
        "eos_empty": "No EOS or deprecated resources detected",
        "opt_title": "Monthly FinOps Optimization Savings by Resource",
        "opt_xlabel": "Estimated Monthly Savings (USD)",
        "opt_callout": "Total: ${monthly:,.0f}/mo  (${annual:,.0f}/yr)",
        "opt_empty": "No optimization recommendations available",
        "priority_p1": "P1 High Impact",
        "priority_p2": "P2 Medium Impact",
        "priority_p3": "P3 Quick Win",
    },
    "zh-TW": {
        "tickets_title": "內部雲端工單分佈（依團隊與作業類型）",
        "tickets_xlabel": "工單數量",
        "tickets_empty": "本期無內部雲端工單紀錄",
        "action_provision": "資源建置",
        "action_modify": "組態變更",
        "action_decommission": "資源下線",
        "action_access": "IAM 權限",
        "action_firewall": "防火牆規則",
        "action_quota": "配額調整",
        "support_title": "GCP 技術支援案件：嚴重性與處理狀態",
        "support_sev_title": "依嚴重性 (P1–P4)",
        "support_status_title": "依解決狀態",
        "support_cases_label": "案件數",
        "support_xlabel": "案件數量",
        "support_empty": "本期無 GCP 支援案件",
        "status_resolved": "已解決",
        "status_in_progress": "處理中",
        "status_waiting_on_customer": "待客戶回覆",
        "status_open": "已開立",
        "eos_title": "資源終止支援 (EOS) 風險時程追蹤",
        "eos_xlabel": "距離 EOS 剩餘天數（負值代表已過期）",
        "eos_today": "EOS 基準線 (0天)",
        "eos_past": "已過 EOS",
        "eos_crit": "<= 30天內",
        "eos_warn": "31–90天內",
        "eos_ok": "> 90天",
        "eos_past_suffix": "天前過期",
        "eos_left_suffix": "天後到期",
        "eos_empty": "目前無 EOS 或棄用資源",
        "opt_title": "FinOps 每月成本優化潛在節省（美元）",
        "opt_xlabel": "預估每月節省金額 (USD)",
        "opt_callout": "合計: ${monthly:,.0f}/月  (年化 ${annual:,.0f}/年)",
        "opt_empty": "目前無成本優化建議",
        "priority_p1": "P1 高影響",
        "priority_p2": "P2 中影響",
        "priority_p3": "P3 快速見效",
    },
    "zh-CN": {
        "tickets_title": "内部云工单分布（按团队与操作类型）",
        "tickets_xlabel": "工单数量",
        "tickets_empty": "本期无内部云工单记录",
        "action_provision": "资源开通",
        "action_modify": "配置变更",
        "action_decommission": "资源下线",
        "action_access": "IAM 权限",
        "action_firewall": "防火墙规则",
        "action_quota": "配额调整",
        "support_title": "GCP 技术支持工单：严重性与处理状态",
        "support_sev_title": "按严重性 (P1–P4)",
        "support_status_title": "按处理状态",
        "support_cases_label": "工单数",
        "support_xlabel": "工单数量",
        "support_empty": "本期无 GCP 技术支持工单",
        "status_resolved": "已解决",
        "status_in_progress": "处理中",
        "status_waiting_on_customer": "待客户回复",
        "status_open": "已创建",
        "eos_title": "资源终止支持 (EOS) 风险时间轴",
        "eos_xlabel": "距 EOS 剩余天数（负值表示已过期）",
        "eos_today": "EOS 基线 (0天)",
        "eos_past": "已过 EOS",
        "eos_crit": "<= 30天内",
        "eos_warn": "31–90天内",
        "eos_ok": "> 90天",
        "eos_past_suffix": "天前过期",
        "eos_left_suffix": "天后到期",
        "eos_empty": "当前无 EOS 或弃用资源",
        "opt_title": "FinOps 月度成本优化潜在节省（美元）",
        "opt_xlabel": "预计月度节省金额 (USD)",
        "opt_callout": "合计: ${monthly:,.0f}/月  (年化 ${annual:,.0f}/年)",
        "opt_empty": "当前无成本优化建议",
        "priority_p1": "P1 高影响",
        "priority_p2": "P2 中影响",
        "priority_p3": "P3 快速见效",
    },
}


def _detect_cjk_font(language: str) -> str | None:
    """Return an installed CJK font family name for Matplotlib, or None if unavailable."""
    candidates = _CJK_FONT_CANDIDATES.get(language, [])
    if not candidates:
        return None

    available_fonts = {f.name for f in fm.fontManager.ttflist}
    for font_name in candidates:
        if font_name in available_fonts:
            return font_name
    return None


def _configure_chart_style(language: str) -> tuple[dict[str, str], str]:
    """Configure Matplotlib rcParams and return localized strings with safe font fallback.

    If ``language`` is CJK (``zh-TW`` or ``zh-CN``) and no verified CJK font is
    installed on the host, this falls back to English chart labels to guarantee
    zero tofu boxes (``□□□``).
    """
    effective_lang = language if language in _CHART_STRINGS else "en"
    font_chain = ["DejaVu Sans", "Helvetica", "Arial", "sans-serif"]

    if effective_lang in ("zh-TW", "zh-CN"):
        cjk_font = _detect_cjk_font(effective_lang)
        if cjk_font is not None:
            font_chain = [cjk_font, "DejaVu Sans", "sans-serif"]
        else:
            effective_lang = "en"

    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = font_chain
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["axes.edgecolor"] = PALETTE["border"]
    plt.rcParams["axes.linewidth"] = 0.8
    plt.rcParams["xtick.color"] = PALETTE["slate"]
    plt.rcParams["ytick.color"] = PALETTE["navy"]

    return _CHART_STRINGS[effective_lang], effective_lang


def _style_clean_axes(ax: plt.Axes, grid_axis: str = "x") -> None:
    """Apply clean corporate styling: remove top/right spines and add subtle gridlines."""
    ax.set_facecolor(PALETTE["white"])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(PALETTE["border"])
    ax.spines["bottom"].set_color(PALETTE["border"])
    ax.grid(axis=grid_axis, linestyle="--", linewidth=0.65, color=PALETTE["grid"], alpha=0.9)
    ax.set_axisbelow(True)


def _render_empty_chart(title: str, message: str, output_path: Path) -> Path:
    """Render a clean placeholder chart when a dataset is empty."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6.8, 4.4), dpi=DPI)
    fig.patch.set_facecolor(PALETTE["white"])
    ax.set_facecolor(PALETTE["surface"])
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color(PALETTE["border"])
    ax.set_title(title, fontsize=12.5, fontweight="bold", color=PALETTE["navy"], pad=12, loc="left")
    ax.text(
        0.5,
        0.5,
        message,
        ha="center",
        va="center",
        fontsize=11,
        color=PALETTE["muted"],
        transform=ax.transAxes,
    )
    fig.tight_layout()
    fig.savefig(output_path, dpi=DPI, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return output_path


def generate_internal_tickets_chart(
    tickets: list[InternalTicketItem],
    output_path: Path,
    language: str = "en",
) -> Path:
    """Generate a horizontal stacked bar chart of internal cloud tickets by team and action type.

    Args:
        tickets: List of ``InternalTicketItem`` records for the reporting month.
        output_path: Destination PNG path inside the workspace.
        language: Target language code (``en``, ``zh-TW``, ``zh-CN``).

    Returns:
        Path to the saved PNG chart image.
    """
    strings, _ = _configure_chart_style(language)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not tickets:
        return _render_empty_chart(strings["tickets_title"], strings["tickets_empty"], output_path)

    action_order = ["provision", "modify", "decommission", "access", "firewall", "quota"]
    team_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    present_actions: set[str] = set()

    for ticket in tickets:
        team_counts[ticket.team][ticket.action_type] += 1
        present_actions.add(ticket.action_type)

    sorted_teams = sorted(
        team_counts.keys(),
        key=lambda t: (sum(team_counts[t].values()), t),
    )
    active_actions = [a for a in action_order if a in present_actions]

    fig, ax = plt.subplots(figsize=(7.0, 4.7), dpi=DPI)
    fig.patch.set_facecolor(PALETTE["white"])
    _style_clean_axes(ax, grid_axis="x")

    y_pos = np.arange(len(sorted_teams))
    left_offsets = np.zeros(len(sorted_teams))

    for action in active_actions:
        values = np.array([team_counts[team][action] for team in sorted_teams], dtype=float)
        color = ACTION_COLORS.get(action, PALETTE["slate"])
        label = strings.get(f"action_{action}", action.title())
        ax.barh(
            y_pos,
            values,
            left=left_offsets,
            height=0.58,
            color=color,
            edgecolor=PALETTE["white"],
            linewidth=0.8,
            label=label,
        )
        left_offsets += values

    max_total = max(float(left_offsets.max()), 1.0)
    for idx, total in enumerate(left_offsets):
        ax.text(
            total + max_total * 0.03,
            y_pos[idx],
            f"{int(total)}",
            va="center",
            ha="left",
            fontsize=9.5,
            fontweight="bold",
            color=PALETTE["navy"],
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(sorted_teams, fontsize=9.5, fontweight="normal")
    ax.set_xlim(0, max_total + max(0.8, max_total * 0.22))
    ax.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax.set_xlabel(strings["tickets_xlabel"], fontsize=9.5, color=PALETTE["slate"], labelpad=8)
    ax.set_title(
        strings["tickets_title"],
        fontsize=12.5,
        fontweight="bold",
        color=PALETTE["navy"],
        loc="left",
        pad=14,
    )

    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.48, -0.17),
        ncol=min(len(active_actions), 3),
        frameon=False,
        fontsize=8.8,
        handlelength=1.2,
        columnspacing=1.2,
    )

    fig.tight_layout()
    fig.savefig(output_path, dpi=DPI, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return output_path


def generate_gcp_support_cases_chart(
    cases: list[GcpSupportTicketItem],
    output_path: Path,
    language: str = "en",
) -> Path:
    """Generate a two-panel chart of GCP Support Cases by Severity (donut) and Status (bars).

    Args:
        cases: List of ``GcpSupportTicketItem`` records for the reporting month.
        output_path: Destination PNG path inside the workspace.
        language: Target language code (``en``, ``zh-TW``, ``zh-CN``).

    Returns:
        Path to the saved PNG chart image.
    """
    strings, _ = _configure_chart_style(language)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not cases:
        return _render_empty_chart(strings["support_title"], strings["support_empty"], output_path)

    sev_order = ["P1", "P2", "P3", "P4"]
    sev_counts = {s: sum(1 for c in cases if c.severity == s) for s in sev_order}
    active_sevs = [s for s in sev_order if sev_counts[s] > 0]
    sev_values = [sev_counts[s] for s in active_sevs]
    sev_colors = [SEVERITY_COLORS[s] for s in active_sevs]

    status_order = ["resolved", "in_progress", "waiting_on_customer", "open"]
    status_counts = {st: sum(1 for c in cases if c.status == st) for st in status_order}
    active_statuses = [st for st in status_order if status_counts[st] > 0]

    fig, (ax_donut, ax_bar) = plt.subplots(
        1,
        2,
        figsize=(7.4, 4.5),
        dpi=DPI,
        gridspec_kw={"width_ratios": [1.05, 1.15]},
    )
    fig.patch.set_facecolor(PALETTE["white"])

    # Left Panel: Severity Donut Chart
    wedges, _ = ax_donut.pie(
        sev_values,
        colors=sev_colors,
        startangle=90,
        counterclock=False,
        wedgeprops={"width": 0.42, "edgecolor": PALETTE["white"], "linewidth": 2.0},
    )
    ax_donut.text(
        0,
        0.08,
        f"{len(cases)}",
        ha="center",
        va="center",
        fontsize=20,
        fontweight="bold",
        color=PALETTE["navy"],
    )
    ax_donut.text(
        0,
        -0.19,
        strings["support_cases_label"],
        ha="center",
        va="center",
        fontsize=9.2,
        color=PALETTE["muted"],
    )
    ax_donut.set_title(
        strings["support_sev_title"],
        fontsize=10.8,
        fontweight="bold",
        color=PALETTE["navy"],
        pad=10,
    )

    legend_labels = [f"{s}: {sev_counts[s]} ({sev_counts[s] / len(cases) * 100:.0f}%)" for s in active_sevs]
    ax_donut.legend(
        wedges,
        legend_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.02),
        ncol=2,
        frameon=False,
        fontsize=8.5,
        handlelength=1.1,
        columnspacing=0.9,
    )

    # Right Panel: Resolution Status Horizontal Bars
    _style_clean_axes(ax_bar, grid_axis="x")
    y_pos = np.arange(len(active_statuses))
    bar_vals = [status_counts[st] for st in active_statuses]
    bar_colors = [STATUS_COLORS.get(st, PALETTE["slate"]) for st in active_statuses]
    bar_labels = [strings.get(f"status_{st}", st.replace("_", " ").title()) for st in active_statuses]

    ax_bar.barh(
        y_pos,
        bar_vals,
        height=0.52,
        color=bar_colors,
        edgecolor=PALETTE["white"],
        linewidth=0.8,
    )
    ax_bar.invert_yaxis()
    max_val = max(bar_vals) if bar_vals else 1
    for idx, val in enumerate(bar_vals):
        ax_bar.text(
            val + max_val * 0.05,
            y_pos[idx],
            f"{val}",
            va="center",
            ha="left",
            fontsize=9.5,
            fontweight="bold",
            color=PALETTE["navy"],
        )

    ax_bar.set_yticks(y_pos)
    ax_bar.set_yticklabels(bar_labels, fontsize=9.2, fontweight="normal")
    ax_bar.set_xlim(0, max_val + max(0.8, max_val * 0.30))
    ax_bar.xaxis.set_major_locator(plt.MaxNLocator(integer=True))
    ax_bar.set_xlabel(strings["support_xlabel"], fontsize=9.2, color=PALETTE["slate"], labelpad=6)
    ax_bar.set_title(
        strings["support_status_title"],
        fontsize=10.8,
        fontweight="bold",
        color=PALETTE["navy"],
        pad=10,
    )

    fig.suptitle(
        strings["support_title"],
        fontsize=12.5,
        fontweight="bold",
        color=PALETTE["navy"],
        x=0.03,
        ha="left",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0.04, 1, 0.92])
    fig.savefig(output_path, dpi=DPI, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return output_path


def generate_eos_risk_chart(
    eos_resources: list[EosResourceItem],
    output_path: Path,
    language: str = "en",
) -> Path:
    """Generate a horizontal EOS risk timeline chart sorted by days remaining.

    Color-codes resources by urgency:
    - Past EOS (``< 0`` days): Coral Red (``#DC2626``)
    - Critical approaching (``0..30`` days): Orange (``#EA580C``)
    - Approaching (``31..90`` days): Amber (``#D97706``)
    - Longer horizon (``> 90`` days): Teal (``#0D9488``)

    Args:
        eos_resources: List of ``EosResourceItem`` records.
        output_path: Destination PNG path inside the workspace.
        language: Target language code (``en``, ``zh-TW``, ``zh-CN``).

    Returns:
        Path to the saved PNG chart image.
    """
    strings, _ = _configure_chart_style(language)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not eos_resources:
        return _render_empty_chart(strings["eos_title"], strings["eos_empty"], output_path)

    sorted_items = sorted(eos_resources, key=lambda r: r.days_remaining)
    y_pos = np.arange(len(sorted_items))
    days_vals = [item.days_remaining for item in sorted_items]

    bar_colors: list[str] = []
    for days in days_vals:
        if days < 0:
            bar_colors.append(PALETTE["coral"])
        elif days <= 30:
            bar_colors.append(PALETTE["orange"])
        elif days <= 90:
            bar_colors.append(PALETTE["amber"])
        else:
            bar_colors.append(PALETTE["teal"])

    labels = [
        f"{item.resource_name}\n({item.service} · {item.current_version})"
        for item in sorted_items
    ]

    fig, ax = plt.subplots(figsize=(7.4, 5.0), dpi=DPI)
    fig.patch.set_facecolor(PALETTE["white"])
    _style_clean_axes(ax, grid_axis="x")

    ax.barh(
        y_pos,
        days_vals,
        height=0.58,
        color=bar_colors,
        edgecolor=PALETTE["white"],
        linewidth=0.8,
    )
    ax.invert_yaxis()
    ax.axvline(0, color=PALETTE["navy"], linewidth=1.3, linestyle="-", zorder=4)

    min_day = min(min(days_vals), -30)
    max_day = max(max(days_vals), 30)
    span = max_day - min_day
    pad_left = max(span * 0.28, 70)
    pad_right = max(span * 0.24, 55)
    ax.set_xlim(min_day - pad_left, max_day + pad_right)

    for idx, days in enumerate(days_vals):
        if days < 0:
            label_text = f"{abs(days)}{strings['eos_past_suffix']}"
            ax.text(
                days - span * 0.025,
                y_pos[idx],
                label_text,
                va="center",
                ha="right",
                fontsize=8.6,
                fontweight="bold",
                color=PALETTE["coral"],
            )
        else:
            label_text = f"+{days}{strings['eos_left_suffix']}"
            text_color = PALETTE["orange"] if days <= 30 else PALETTE["amber"] if days <= 90 else PALETTE["teal"]
            ax.text(
                days + span * 0.025,
                y_pos[idx],
                label_text,
                va="center",
                ha="left",
                fontsize=8.6,
                fontweight="bold",
                color=text_color,
            )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.3, linespacing=1.15)
    ax.set_xlabel(strings["eos_xlabel"], fontsize=9.2, color=PALETTE["slate"], labelpad=8)
    ax.set_title(
        strings["eos_title"],
        fontsize=12.3,
        fontweight="bold",
        color=PALETTE["navy"],
        loc="left",
        pad=14,
    )

    legend_handles = [
        mpatches.Patch(color=PALETTE["coral"], label=strings["eos_past"]),
        mpatches.Patch(color=PALETTE["orange"], label=strings["eos_crit"]),
        mpatches.Patch(color=PALETTE["amber"], label=strings["eos_warn"]),
        mpatches.Patch(color=PALETTE["teal"], label=strings["eos_ok"]),
    ]
    ax.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.45, -0.16),
        ncol=4,
        frameon=False,
        fontsize=8.3,
        handlelength=1.1,
        columnspacing=1.0,
    )

    fig.tight_layout()
    fig.savefig(output_path, dpi=DPI, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return output_path


def generate_optimization_savings_chart(
    optimizations: list[OptimizationRecommendation],
    output_path: Path,
    language: str = "en",
) -> Path:
    """Generate a ranked horizontal bar chart of monthly USD optimization savings.

    Includes an executive callout banner displaying both total monthly and
    annualized USD savings.

    Args:
        optimizations: List of ``OptimizationRecommendation`` records.
        output_path: Destination PNG path inside the workspace.
        language: Target language code (``en``, ``zh-TW``, ``zh-CN``).

    Returns:
        Path to the saved PNG chart image.
    """
    strings, _ = _configure_chart_style(language)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not optimizations:
        return _render_empty_chart(strings["opt_title"], strings["opt_empty"], output_path)

    ranked = sorted(
        optimizations,
        key=lambda o: o.estimated_monthly_savings_usd,
        reverse=True,
    )
    total_monthly = sum(o.estimated_monthly_savings_usd for o in ranked)
    total_annual = total_monthly * 12.0

    y_pos = np.arange(len(ranked))
    savings = [o.estimated_monthly_savings_usd for o in ranked]
    colors = [PRIORITY_COLORS.get(o.priority, PALETTE["blue"]) for o in ranked]
    labels = [f"{o.resource_name}\n({o.service} · {o.project_id})" for o in ranked]

    fig, ax = plt.subplots(figsize=(7.4, 5.0), dpi=DPI)
    fig.patch.set_facecolor(PALETTE["white"])
    _style_clean_axes(ax, grid_axis="x")

    ax.barh(
        y_pos,
        savings,
        height=0.58,
        color=colors,
        edgecolor=PALETTE["white"],
        linewidth=0.8,
    )
    ax.invert_yaxis()

    max_saving = max(savings) if savings else 100.0
    ax.set_xlim(0, max_saving * 1.28)

    for idx, amount in enumerate(savings):
        ax.text(
            amount + max_saving * 0.025,
            y_pos[idx],
            f"${amount:,.0f}/mo",
            va="center",
            ha="left",
            fontsize=8.8,
            fontweight="bold",
            color=PALETTE["navy"],
            parse_math=False,
        )

    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8.3, linespacing=1.15)
    ax.set_xlabel(strings["opt_xlabel"], fontsize=9.2, color=PALETTE["slate"], labelpad=8)
    ax.set_title(
        strings["opt_title"],
        fontsize=12.3,
        fontweight="bold",
        color=PALETTE["navy"],
        loc="left",
        pad=26,
    )

    # Annualized savings executive callout badge
    callout_text = strings["opt_callout"].format(monthly=total_monthly, annual=total_annual)
    ax.text(
        0.0,
        1.025,
        callout_text,
        transform=ax.transAxes,
        ha="left",
        va="bottom",
        fontsize=9.2,
        fontweight="bold",
        color=PALETTE["teal"],
        parse_math=False,
        bbox={
            "boxstyle": "round,pad=0.35",
            "facecolor": "#F0FDFA",
            "edgecolor": PALETTE["teal"],
            "linewidth": 0.9,
        },
    )

    legend_handles = [
        mpatches.Patch(color=PRIORITY_COLORS["P1"], label=strings["priority_p1"]),
        mpatches.Patch(color=PRIORITY_COLORS["P2"], label=strings["priority_p2"]),
        mpatches.Patch(color=PRIORITY_COLORS["P3"], label=strings["priority_p3"]),
    ]
    ax.legend(
        handles=legend_handles,
        loc="upper center",
        bbox_to_anchor=(0.45, -0.16),
        ncol=3,
        frameon=False,
        fontsize=8.5,
        handlelength=1.1,
        columnspacing=1.1,
    )

    fig.tight_layout()
    fig.savefig(output_path, dpi=DPI, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return output_path


def generate_all_charts(
    payload: MonthlyReportPayload,
    charts_dir: Path,
    language: str = "en",
) -> dict[str, Path]:
    """Generate all four executive PNG charts for a monthly report payload.

    Args:
        payload: Structured ``MonthlyReportPayload`` containing monthly operations data.
        charts_dir: Directory inside the workspace where chart PNGs will be saved.
        language: Target language code (``en``, ``zh-TW``, ``zh-CN``).

    Returns:
        Mapping of logical chart keys (``internal_tickets``, ``gcp_support_cases``,
        ``eos_risk``, ``optimization_savings``) to their generated PNG ``Path`` objects.
    """
    charts_dir.mkdir(parents=True, exist_ok=True)
    return {
        "internal_tickets": generate_internal_tickets_chart(
            payload.internal_tickets,
            charts_dir / "chart_internal_tickets.png",
            language=language,
        ),
        "gcp_support_cases": generate_gcp_support_cases_chart(
            payload.gcp_support_tickets,
            charts_dir / "chart_gcp_support_cases.png",
            language=language,
        ),
        "eos_risk": generate_eos_risk_chart(
            payload.eos_resources,
            charts_dir / "chart_eos_risk.png",
            language=language,
        ),
        "optimization_savings": generate_optimization_savings_chart(
            payload.optimizations,
            charts_dir / "chart_optimization_savings.png",
            language=language,
        ),
    }
