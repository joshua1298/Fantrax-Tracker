import streamlit as st
from fantrax_auth import get_league
import html

st.set_page_config(page_title="Fantrax Line Combinations", layout="wide")
# ---------------------------------------------------------------------------
# Custom styling for NHL / Daily Faceoff style player cards
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .line-header {
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #9aa4b2;
        margin: 0.45rem 0 0.25rem 0;
        border-bottom: 1px solid #2b3440;
        padding-bottom: 0.15rem;
    }
    .player-card {
        background: #161b22;
        border: 1px solid #2d3748;
        border-radius: 8px;
        padding: 0.45rem 0.65rem;
        display: flex;
        align-items: center;
        gap: 0.65rem;
        margin-bottom: 0.2rem;
    }
    .fpg-badge {
        background: #1f6feb;
        color: #ffffff;
        font-weight: 800;
        font-size: 1.1rem;
        min-width: 50px;
        height: 48px;
        border-radius: 8px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        line-height: 1.05;
    }
    .fpg-label {
        font-size: 0.62rem;
        font-weight: 600;
        opacity: 0.85;
        text-transform: uppercase;
    }
    .player-info {
        display: flex;
        flex-direction: column;
        min-width: 0;
    }
    .player-name {
        font-weight: 700;
        font-size: 0.98rem;
        color: #f0f6fc;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .player-meta {
        font-size: 0.8rem;
        color: #9aa4b2;
        margin-top: 0.15rem;
    }
    .empty-slot {
        background: #0d1117;
        border: 1px dashed #30363d;
        border-radius: 8px;
        padding: 0.55rem;
        text-align: center;
        color: #6e7681;
        font-size: 0.8rem;
        margin-bottom: 0.2rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Helpers: safe extraction, salary formatting, and OVR calculation
# ---------------------------------------------------------------------------
def format_salary(value) -> str:
    if value is None or value == "":
        return "—"
    try:
        num = float(str(value).replace("$", "").replace(",", ""))
        if num >= 1_000_000:
            return f"${num / 1_000_000:.2f}M"
        if num >= 1_000:
            return f"${num / 1_000:.0f}K"
        return f"${num:,.0f}"
    except ValueError:
        return str(value)


def calc_ovr(fpg: float, min_fpg: float, max_fpg: float) -> int:
    """Scales FP/G linearly into an NHL-style 65–95 overall rating."""
    if max_fpg <= min_fpg:
        return 80
    pct = (fpg - min_fpg) / (max_fpg - min_fpg)
    return int(round(65 + pct * 30))


def build_player_dict(raw_player, team_name: str = "") -> dict:
    """Normalizes a Fantrax player object/dict into one simple dictionary."""
    if isinstance(raw_player, dict):
        name = raw_player.get("name", "Unknown")
        pos = str(raw_player.get("position", raw_player.get("pos", ""))).upper()
        salary = raw_player.get("salary", raw_player.get("cap_hit", 0))
        fpg = raw_player.get("fpg", raw_player.get("fantasy_points_per_game", 0.0))
        nhl_team = raw_player.get("team", raw_player.get("pro_team", ""))
    else:
        name = getattr(raw_player, "name", str(raw_player))
        pos = str(getattr(raw_player, "pos", getattr(raw_player, "position", ""))).upper()
        salary = getattr(raw_player, "salary", 0)
        fpg = getattr(raw_player, "fpg", 0.0)
        nhl_team = getattr(raw_player, "team", "")

    try:
        fpg_val = float(fpg) if fpg not in (None, "") else 0.0
    except ValueError:
        fpg_val = 0.0

    # Normalize multi-position strings like "LW,RW" to primary position
    primary_pos = pos.split(",")[0].split("/")[0].strip()

    return {
        "name": name,
        "pos": primary_pos,
        "raw_pos": pos or "—",
        "salary": salary,
        "fpg": fpg_val,
        "nhl_team": nhl_team,
        "fantasy_team": team_name,
    }


def render_player_card(player: dict | None, badge_mode: str, min_fpg: float, max_fpg: float) -> None:
    if not player:
        st.markdown('<div class="empty-slot">Empty Slot</div>', unsafe_allow_html=True)
        return

    if badge_mode == "Overall (OVR)":
        badge_val = str(calc_ovr(player["fpg"], min_fpg, max_fpg))
        badge_lbl = "OVR"
    else:
        badge_val = f"{player['fpg']:.1f}"
        badge_lbl = "FP/G"

    meta_parts = [format_salary(player["salary"]), player["raw_pos"]]
    if player["nhl_team"]:
        meta_parts.append(player["nhl_team"])
    meta_text = " · ".join(meta_parts)

    st.markdown(
        f"""
        <div class="player-card">
            <div class="fpg-badge">
                <span>{badge_val}</span>
                <span class="fpg-label">{badge_lbl}</span>
            </div>
            <div class="player-info">
                <div class="player-name">{html.escape(player['name'])}</div>
                <div class="player-meta">{html.escape(meta_text)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_cached_league():
    return get_league()


def _extract_salaries_from_roster(roster_obj) -> dict[str, str]:
    """Builds a {scorerId: salary_str} map from the raw Fantrax roster tables."""
    salaries = {}
    for table in roster_obj._data.get("tables", []):
        headers = table.get("header", {}).get("cells", [])
        salary_idx = None
        for idx, h in enumerate(headers):
            sort_key = str(h.get("sortKey", "")).upper()
            short_name = str(h.get("shortName", "")).upper()
            name = str(h.get("name", "")).upper()
            if "SALARY" in sort_key or short_name == "SAL" or "SALARY" in name:
                salary_idx = idx
                break

        if salary_idx is None:
            continue

        for row in table.get("rows", []):
            scorer = row.get("scorer")
            cells = row.get("cells", [])
            if scorer and salary_idx < len(cells):
                scorer_id = scorer.get("scorerId")
                val = cells[salary_idx].get("content", "")
                if scorer_id and val not in (None, ""):
                    salaries[scorer_id] = str(val)

    return salaries


def _extract_cap_info(roster_obj) -> dict[str, float]:
    cap_info = {"used": 0.0, "cap": 0.0}
    info_list = roster_obj._data.get("miscData", {}).get("salaryInfo", {}).get("info", [])
    for item in info_list:
        if item.get("key") == "salaryUsed":
            cap_info["used"] = float(item.get("value", 0.0))
        elif item.get("key") == "salaryCap":
            cap_info["cap"] = float(item.get("value", 0.0))
    return cap_info


def _find_salary_in_dict(data: dict | None):
    if not isinstance(data, dict):
        return None
    for key, val in data.items():
        if "salary" in key.lower() or "cap" in key.lower():
            if isinstance(val, (int, float, str)) and val != "":
                return val
        elif isinstance(val, dict):
            nested = _find_salary_in_dict(val)
            if nested is not None:
                return nested
    return None


def build_player_dict_from_row(row, team_name: str = "", salary_map: dict | None = None) -> dict | None:
    """Extracts player info, FP/G, and salary from a RosterRow."""
    player = getattr(row, "player", None)
    if player is None:
        return None

    name = str(getattr(player, "name", "Unknown"))
    raw_pos = str(getattr(player, "pos_short_name", "") or "").upper()
    nhl_team = str(getattr(player, "team_short_name", getattr(player, "team_name", "")) or "")
    fpg_raw = getattr(row, "fantasy_points_per_game", None)

    scorer_id = getattr(player, "id", None)
    salary = (salary_map or {}).get(scorer_id, 0)

    try:
        fpg_val = float(fpg_raw) if fpg_raw is not None else 0.0
    except (ValueError, TypeError):
        fpg_val = 0.0

    primary_pos = raw_pos.split(",")[0].split("/")[0].strip()

    return {
            "name": name,
            "pos": primary_pos,
            "raw_pos": raw_pos or "—",
            "salary": salary,
            "fpg": fpg_val,
            "nhl_team": nhl_team,
            "fantasy_team": team_name,
            "on_ir": bool(getattr(player, "injured_reserve", False)),
        }


@st.cache_data(ttl=300, show_spinner="Loading league rosters...")
def load_teams_and_players(_league_obj):
    teams = {}
    cap_by_team = {}
    valid_periods = sorted(_league_obj.scoring_dates.keys())

    for team in getattr(_league_obj, "teams", []) or []:
        t_name = str(getattr(team, "name", str(team)))
        try:
            roster_obj = team.roster()
        except KeyError as err:
            missing_period = err.args[0]
            earlier_periods = [p for p in valid_periods if p < missing_period]
            fallback_period = earlier_periods[-1] if earlier_periods else valid_periods[-1]
            roster_obj = _league_obj.team_roster(
                team_id=team.id,
                period_number=fallback_period,
            )

        salary_map = _extract_salaries_from_roster(roster_obj)
        cap_by_team[t_name] = _extract_cap_info(roster_obj)
        players = []
        for row in getattr(roster_obj, "rows", []) or []:
            p_dict = build_player_dict_from_row(row, t_name, salary_map)
            if p_dict is not None:
                players.append(p_dict)
        teams[t_name] = players

    return teams, cap_by_team

try:
    league = get_cached_league()
    teams_data, cap_data = load_teams_and_players(league)
except Exception as e:
    st.error(f"Failed to load fantrax: {e}")
    st.exception(e)
    st.stop()

team_names = sorted(teams_data.keys())
pages = team_names + ["Free Agents"]
if not pages:
    st.warning("No teams or pages available.")
    st.stop()

if "active_page" not in st.session_state:
    st.session_state["active_page"] = pages[0]

active_page = st.session_state["active_page"]
if active_page not in pages:
    active_page = pages[0]
    st.session_state["active_page"] = active_page

def _on_section_change():
    section = st.session_state["sidebar_section_radio"]
    if section == "Free Agents":
        st.session_state["active_page"] = "Free Agents"
        st.session_state["main_page_select"] = "Free Agents"
    else:
        if st.session_state["active_page"] == "Free Agents":
            st.session_state["active_page"] = team_names[0]
            st.session_state["main_page_select"] = team_names[0]
            st.session_state["sidebar_page_radio"] = team_names[0]

def _on_team_radio_change():
    picked = st.session_state["sidebar_page_radio"]
    st.session_state["active_page"] = picked
    st.session_state["main_page_select"] = picked

def _on_dropdown_change():
    picked = st.session_state["main_page_select"]
    st.session_state["active_page"] = picked
    if picked == "Free Agents":
        st.session_state["sidebar_section_radio"] = "Free Agents"
    else:
        st.session_state["sidebar_section_radio"] = "Teams"
        st.session_state["sidebar_page_radio"] = picked

# Compute league-wide FP/G range so OVR ratings stay consistent across pages
all_fpgs = [p["fpg"] for roster in teams_data.values() for p in roster if p["fpg"] > 0]
league_min_fpg = min(all_fpgs) if all_fpgs else 0.0
league_max_fpg = max(all_fpgs) if all_fpgs else 1.0

# ---------------------------------------------------------------------------
# Sidebar Navigation
# ---------------------------------------------------------------------------
if "active_page" not in st.session_state:
    st.session_state["active_page"] = pages[0]
if "main_page_select" not in st.session_state:
    st.session_state["main_page_select"] = st.session_state["active_page"]
if "sidebar_section_radio" not in st.session_state:
    st.session_state["sidebar_section_radio"] = (
        "Free Agents" if st.session_state["active_page"] == "Free Agents" else "Teams"
    )
if "sidebar_page_radio" not in st.session_state and team_names:
    st.session_state["sidebar_page_radio"] = (
        st.session_state["active_page"]
        if st.session_state["active_page"] in team_names
        else team_names[0]
    )


default_section = "Free Agents" if active_page == "Free Agents" else "Teams"
if "sidebar_section_radio" not in st.session_state:
    st.session_state["sidebar_section_radio"] = default_section

section_mode = st.sidebar.radio(
    "Pages",
    ["Teams", "Free Agents"],
    key="sidebar_section_radio",
    label_visibility="collapsed",
    on_change=_on_section_change,
)

if section_mode != "Free Agents":
    st.sidebar.title("All Team Pages")
    team_index = team_names.index(active_page) if active_page in team_names else 0
    selected_team = st.sidebar.radio(
        "Teams",
        team_names,
        key="sidebar_page_radio",
        on_change=_on_team_radio_change,
    )
else:
    selected_team = "Free Agents"

if st.sidebar.button("Refresh League Data"):
    load_teams_and_players.clear()
    st.rerun()

# Main page dropdown synced to active_page
col_select, _ = st.columns((0.35, 0.65), vertical_alignment="bottom")
with col_select:
    selected_page = st.selectbox(
        "Select team or page",
        pages,
        key="main_page_select",
        on_change=_on_dropdown_change,
    )

# Read the toggle state after it is rendered (or read st.session_state.get("badge_mode_toggle", False))
use_ovr = bool(st.session_state.get("badge_mode_toggle", False))
badge_mode = "Overall (OVR)" if use_ovr else "FP/G"

all_fpgs = [p["fpg"] for roster in teams_data.values() for p in roster if p["fpg"] > 0]
league_min_fpg = min(all_fpgs) if all_fpgs else 0.0
league_max_fpg = max(all_fpgs) if all_fpgs else 1.0


if selected_page == "Free Agents":
    st.title("Free Agents")
    
    st.caption("Filter available players by position or search by name.")

    col_search, col_pos, col_toggle = st.columns([2, 1, 1], vertical_alignment="bottom")
    search_query = col_search.text_input("Search player name")
    pos_filter = col_pos.selectbox("Position", ["All", "LW", "C", "RW", "D", "G"])
    use_ovr = col_toggle.toggle("Show OVR", value=False, key="badge_mode_toggle")

    # Placeholder hook: wire your league's free agent endpoint once you confirm its shape
    free_agents = []
    if hasattr(league, "free_agents"):
        raw_fa = league.free_agents() if callable(league.free_agents) else league.free_agents
        if isinstance(raw_fa, list):
            free_agents = [build_player_dict(p, "FA") for p in raw_fa]

    if search_query:
        free_agents = [p for p in free_agents if search_query.lower() in p["name"].lower()]
    if pos_filter != "All":
        free_agents = [p for p in free_agents if pos_filter in p["raw_pos"]]

    free_agents = sorted(free_agents, key=lambda x: x["fpg"], reverse=True)

    if free_agents:
        st.dataframe(
            [
                {
                    "Player": p["name"],
                    "Pos": p["raw_pos"],
                    "FP/G": round(p["fpg"], 2),
                    "OVR": calc_ovr(p["fpg"], league_min_fpg, league_max_fpg),
                    "Salary": format_salary(p["salary"]),
                }
                for p in free_agents
            ],
            width="stretch",
            hide_index=True,
        )
    else:
        st.info(
            "No free agents found"
        )
else:
    roster = teams_data.get(selected_page, [])

    # title_col, toggle_col = st.columns([.30, .70], vertical_alignment="bottom", gap="small")
    # with title_col:
    #     st.title(selected_page)
    # with toggle_col:
    #     use_ovr = st.toggle("Show OVR", value=False, key="badge_mode_toggle")

    st.title(selected_page)
    use_ovr = st.toggle("Show OVR", value=False, key="badge_mode_toggle")

    total_salary = 0.0
    for p in roster:
        try:
            total_salary += float(str(p["salary"]).replace("$", "").replace(",", ""))
        except (ValueError, TypeError):
            pass
    team_cap = cap_data.get(selected_page, {"used": total_salary, "cap": 0.0})
    cap_used = team_cap["used"] or total_salary
    cap_limit = team_cap["cap"]
    cap_display = format_salary(cap_used)
    if cap_limit > 0:
        pct = (cap_used / cap_limit) * 100
        cap_display = f"{cap_display} ({pct:.1f}%)"

    c1, c2, c3 = st.columns(3)
    c1.metric("Rostered Players", len(roster))
    c2.metric("Team Cap Hit", cap_display)
    avg_fpg = sum(p["fpg"] for p in roster) / len(roster) if roster else 0.0
    c3.metric("Avg FP/G", f"{avg_fpg:.2f}")

    # Sort each position group highest FP/G first so Line 1 / Pair 1 / Starter appear at the top
    def by_pos(valid_positions):
        group = [p for p in roster if p["pos"] in valid_positions]
        return sorted(group, key=lambda x: x["fpg"], reverse=True)

    lw_list = by_pos({"LW"})
    c_list = by_pos({"C"})
    rw_list = by_pos({"RW"})
    d_list = by_pos({"D", "LD", "RD"})
    g_list = by_pos({"G"})

    # Forwards: 4 Lines (LW - C - RW)
    with st.container():
        st.subheader("Forwards")
        for line_idx in range(4):
            col_lw, col_c, col_rw = st.columns(3)
            with col_lw:
                render_player_card(lw_list[line_idx] if line_idx < len(lw_list) else None, badge_mode, league_min_fpg, league_max_fpg)
            with col_c:
                render_player_card(c_list[line_idx] if line_idx < len(c_list) else None, badge_mode, league_min_fpg, league_max_fpg)
            with col_rw:
                render_player_card(rw_list[line_idx] if line_idx < len(rw_list) else None, badge_mode, league_min_fpg, league_max_fpg)

    # Defense: 3 Pairs
    with st.container():
        st.subheader("Defense")
        for pair_idx in range(3):
            col_ld, col_rd = st.columns(2)
            left_d = d_list[pair_idx * 2] if pair_idx * 2 < len(d_list) else None
            right_d = d_list[pair_idx * 2 + 1] if pair_idx * 2 + 1 < len(d_list) else None
            with col_ld:
                render_player_card(left_d, badge_mode, league_min_fpg, league_max_fpg)
            with col_rd:
                render_player_card(right_d, badge_mode, league_min_fpg, league_max_fpg)

    # Goalies
    with st.container():
        st.subheader("Goalies")
        col_g1, col_g2 = st.columns(2)
        with col_g1:
            render_player_card(g_list[0] if len(g_list) > 0 else None, badge_mode, league_min_fpg, league_max_fpg)
        with col_g2:
            render_player_card(g_list[1] if len(g_list) > 1 else None, badge_mode, league_min_fpg, league_max_fpg)

    # Fallback table for extras / scratched players / IR
    placed_names = {
        p["name"]
        for p in (lw_list[:4] + c_list[:4] + rw_list[:4] + d_list[:6] + g_list[:2])
    }
    ir_players = [p for p in roster if p.get("on_ir")]
    bench_players = [
        p for p in roster
        if p["name"] not in placed_names and not p.get("on_ir")
    ]

    def _render_extra_table(title: str, players_list: list[dict]):
        with st.container():
            st.subheader(title)
            if not players_list:
                st.caption("None")
                return
            st.dataframe(
                [
                    {
                        "Player": p["name"],
                        "Pos": p["raw_pos"],
                        "FP/G": round(p["fpg"], 2),
                        "OVR": calc_ovr(p["fpg"], league_min_fpg, league_max_fpg),
                        "Salary": format_salary(p["salary"]),
                    }
                    for p in sorted(players_list, key=lambda x: x["fpg"], reverse=True)
                ],
                width="stretch",
                hide_index=True,
            )

    if bench_players or ir_players:
        with st.container():
            _render_extra_table("Bench", bench_players)
        with st.container():
            _render_extra_table("Injured Reserve (IR)", ir_players)
