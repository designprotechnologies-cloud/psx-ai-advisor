import ast
from pathlib import Path

app_path = Path("app.py")
txt = app_path.read_text(encoding="utf-8")

helper_block = '''
def show_scan_notifications(up_items: list[str], down_items: list[str]):
    if up_items:
        st.toast(f"UP Alert: {', '.join(up_items[:3])}", icon="📈")
        st.markdown(
            "<div style='background:rgba(22,163,74,0.16);border-left:5px solid #22c55e;padding:10px 14px;border-radius:8px;margin:8px 0;'>"
            "<strong>NEW UPSIDE SCAN ALERT</strong><br/>"
            + "<br/>".join(f"• {x}" for x in up_items[:5])
            + "</div>",
            unsafe_allow_html=True,
        )
    if down_items:
        st.toast(f"DOWN Risk Alert: {', '.join(down_items[:3])}", icon="📉")
        st.markdown(
            "<div style='background:rgba(220,38,38,0.16);border-left:5px solid #ef4444;padding:10px 14px;border-radius:8px;margin:8px 0;'>"
            "<strong>NEW DOWNSIDE RISK ALERT</strong><br/>"
            + "<br/>".join(f"• {x}" for x in down_items[:5])
            + "</div>",
            unsafe_allow_html=True,
        )
'''

if "def show_scan_notifications(" not in txt:
    anchor = "def render_highlighted_tip_alerts():"
    idx = txt.find(anchor)
    if idx != -1:
        txt = txt[:idx] + helper_block + "\n" + txt[idx:]

old_t1_msg = 'st.success(f"Top {len(top_5)} Upar Jane Walay Shares (PKR {picks_amt:,.0f} ke hisab se):")'
new_t1_msg = (
    'show_scan_notifications([f"{i[\'symbol\']} (PKR {i[\'price\']:.2f}) - {i[\'reason\']}" for i in top_5], [])\n'
    '            st.success(f"Top {len(top_5)} Upar Jane Walay Shares (PKR {picks_amt:,.0f} ke hisab se):")'
)
txt = txt.replace(old_t1_msg, new_t1_msg)

old_t2_cols = "col_up, col_down = st.columns(2)"
new_t2_cols = (
    "show_scan_notifications([t for _, t in up_list[:5]], [t for _, t in down_list[:5]])\n"
    "        col_up, col_down = st.columns(2)"
)
txt = txt.replace(old_t2_cols, new_t2_cols)

ast.parse(txt)
app_path.write_text(txt, encoding="utf-8")
print("INSTANT SCAN ALERTS ADDED & SYNTAX OK!")
