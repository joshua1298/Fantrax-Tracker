import streamlit as st
from fantrax_auth import get_league

st.set_page_config(page_title="Fantrax Line Combinations", layout="wide")

# ---------------------------------------------------------------------------
# Custom styling for NHL / Daily Faceoff style player cards
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .line-header {
        font-size: 0.9rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #9aa4b2;
        margin: 1.25rem 0 0.45rem 0;
        border-bottom: 1px solid #2b3440;
        padding-bottom: 0.25rem;
    }
    .player-card {
        background: #161b22;
        border: 1px solid #2d3748;
        border-radius: 10px;
        padding: 0.7rem 0.85rem;
        display: flex;
        align-items: center;
        gap: 0.8rem;
        margin-bottom: 0.5rem;
    }
    .fpg-badge {
        background: #1f6feb;
        color: #ffffff;
        font-weight: 800;
        font-size: 1.25rem;
        min-width: 58px;
        height: 58px;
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
        border-radius: 10px;
        padding: 0.9rem;
        text-align: center;
        color: #6e7681;
        font-size: 0.85rem;
        margin-bottom: 0.5rem;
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
                <div class="player-name">{player['name']}</div>
                <div class="player-meta">{meta_text}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Connect to Fantrax via your existing fantrax_auth.py
# ---------------------------------------------------------------------------
try:
    league = get_league()
except Exception as exc:
    st.error(f"Failed to connect to Fantrax: {exc}")
    st.exception(exc)
    st.stop()


def load_teams_and_players(league_obj):
    """Extracts {team_name: [player_dict, ...]} from the Fantrax league."""
    teams = {}
    raw_teams = getattr(league_obj, "teams", {})
    if callable(raw_teams):
        raw_teams = raw_teams()

    if isinstance(raw_teams, dict):
        team_iter = raw_teams.values()
    elif isinstance(raw_teams, list):
        team_iter = raw_teams
    else:
        team_iter = []

    for team in team_iter:
        t_name = getattr(team, "name", str(team))
        roster = getattr(team, "roster", None)
        players = []

        if roster is not None:
            raw_rows = getattr(roster, "rows", roster)
            if isinstance(raw_rows, list):
                for row in raw_rows:
                    p_obj = getattr(row, "player", row)
                    players.append(build_player_dict(p_obj, t_name))

        teams[t_name] = players

    return teams


teams_data = load_teams_and_players(league)

# Compute league-wide FP/G range so OVR ratings stay consistent across pages
all_fpgs = [p["fpg"] for roster in teams_data.values() for p in roster if p["fpg"] > 0]
league_min_fpg = min(all_fpgs) if all_fpgs else 0.0
league_max_fpg = max(all_fpgs) if all_fpgs else 1.0


# ---------------------------------------------------------------------------
# Sidebar Navigation
# ---------------------------------------------------------------------------
st.sidebar.title("League Pages")
team_names = sorted(teams_data.keys())
pages = team_names + ["Free Agents"]
selected_page = st.sidebar.radio("View", pages)

badge_mode = st.sidebar.radio("Card Badge", ["FP/G", "Overall (OVR)"])

if st.sidebar.button("Refresh League Data"):
    st.cache_resource.clear()
    st.rerun()


# ---------------------------------------------------------------------------
# Page 1: Team Line Combinations (NHL Franchise Mode / Daily Faceoff layout)
# ---------------------------------------------------------------------------
if selected_page != "Free Agents":
    roster = teams_data.get(selected_page, [])

    st.title(selected_page)

    total_salary = 0.0
    for p in roster:
        try:
            total_salary += float(str(p["salary"]).replace("$", "").replace(",", ""))
        except (ValueError, TypeError):
            pass

    c1, c2, c3 = st.columns(3)
    c1.metric("Rostered Players", len(roster))
    c2.metric("Team Cap Hit", format_salary(total_salary))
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
    st.subheader("Forwards")
    for line_idx in range(4):
        st.markdown(f'<div class="line-header">Line {line_idx + 1}</div>', unsafe_allow_html=True)
        col_lw, col_c, col_rw = st.columns(3)
        with col_lw:
            render_player_card(lw_list[line_idx] if line_idx < len(lw_list) else None, badge_mode, league_min_fpg, league_max_fpg)
        with col_c:
            render_player_card(c_list[line_idx] if line_idx < len(c_list) else None, badge_mode, league_min_fpg, league_max_fpg)
        with col_rw:
            render_player_card(rw_list[line_idx] if line_idx < len(rw_list) else None, badge_mode, league_min_fpg, league_max_fpg)

    # Defense: 3 Pairs
    st.subheader("Defense")
    for pair_idx in range(3):
        st.markdown(f'<div class="line-header">Pair {pair_idx + 1}</div>', unsafe_allow_html=True)
        col_ld, col_rd = st.columns(2)
        left_d = d_list[pair_idx * 2] if pair_idx * 2 < len(d_list) else None
        right_d = d_list[pair_idx * 2 + 1] if pair_idx * 2 + 1 < len(d_list) else None
        with col_ld:
            render_player_card(left_d, badge_mode, league_min_fpg, league_max_fpg)
        with col_rd:
            render_player_card(right_d, badge_mode, league_min_fpg, league_max_fpg)

    # Goalies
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
    extras = [p for p in roster if p["name"] not in placed_names]
    if extras:
        st.subheader("Bench / Extra Roster Spots")
        st.dataframe(
            [
                {
                    "Player": p["name"],
                    "Pos": p["raw_pos"],
                    "FP/G": round(p["fpg"], 2),
                    "OVR": calc_ovr(p["fpg"], league_min_fpg, league_max_fpg),
                    "Salary": format_salary(p["salary"]),
                }
                for p in sorted(extras, key=lambda x: x["fpg"], reverse=True)
            ],
            use_container_width=True,
            hide_index=True,
        )


# ---------------------------------------------------------------------------
# Page 2: Free Agents
# ---------------------------------------------------------------------------
else:
    st.title("Free Agents")
    st.caption("Filter available players by position or search by name.")

    col_search, col_pos = st.columns([2, 1])
    search_query = col_search.text_input("Search player name")
    pos_filter = col_pos.selectbox("Position", ["All", "LW", "C", "RW", "D", "G"])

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
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info(
            "No free agents loaded yet. If `league.free_agents` returns a different structure "
            "or isn't exposed for your league type, inspect it once in Python and plug those fields into `free_agents`."
        )
