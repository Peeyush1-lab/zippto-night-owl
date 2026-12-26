"""Render the final combined PDF from validated aggregate CSVs (no raw data in PDF)."""
from pathlib import Path
from copy import deepcopy
from xml.sax.saxutils import escape
import json
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak, KeepTogether
from reportlab.lib.enums import TA_LEFT

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs'
REPORT=ROOT/'reports'/'Zippto_Night_Owl_Final_Report.pdf'
REPORT.parent.mkdir(exist_ok=True)
W=A4[0]-84
styles={
 'title':ParagraphStyle('title',fontName='Helvetica-Bold',fontSize=19,leading=23,spaceAfter=10),
 'h':ParagraphStyle('heading',fontName='Helvetica-Bold',fontSize=13,leading=16,spaceBefore=9,spaceAfter=6,keepWithNext=True),
 'body':ParagraphStyle('body',fontName='Helvetica',fontSize=10,leading=14,spaceAfter=8),
 'small':ParagraphStyle('small',fontName='Helvetica',fontSize=8.7,leading=11,spaceAfter=5),
 'cell':ParagraphStyle('cell',fontName='Helvetica',fontSize=8.5,leading=11,splitLongWords=1),
 'head':ParagraphStyle('thead',fontName='Helvetica-Bold',fontSize=8.5,leading=11,splitLongWords=1),
 'query':ParagraphStyle('query',fontName='Courier',fontSize=7.9,leading=10,splitLongWords=1),
}
story=[]

def read(name): return pd.read_csv(OUT/name)
def jread(name): return json.loads((OUT/name).read_text(encoding='utf-8'))
def clean(v):
    if pd.isna(v): return 'N/A'
    return str(v).replace('₹','INR ').replace('−','-').replace('–','-').replace('—','-').replace('×','x').replace('’',"'").replace('“','"').replace('”','"')
def para(v,style='body'): return Paragraph(escape(clean(v)).replace('\n','<br/>'),styles[style])
def p(v,style='body'): story.append(para(v,style))
def h(v): p(v,'h')
def page(v):
    if story: story.append(PageBreak())
    p(v,'title')
def fmt(v,n=2): return 'N/A' if pd.isna(v) else f'{v:,.{n}f}'
def pv(v): return 'N/A' if pd.isna(v) else ('underflow' if v == 0 else f'{v:.3g}')
def money(v,n=2): return 'INR '+fmt(v,n)
def pc(v): return fmt(v)+'%'
def table(headers,rows,widths,query_col=None):
    data=[[para(v,'head') for v in headers]]
    for row in rows:
        data.append([para(v,'query' if i==query_col else 'cell') for i,v in enumerate(row)])
    t=Table(data,colWidths=[W*x for x in widths],repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E8E8E8')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LINEBELOW',(0,0),(-1,0),.6,colors.HexColor('#999999')),('LINEBELOW',(0,1),(-1,-1),.35,colors.HexColor('#DDDDDD')),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.append(t);story.append(Spacer(1,8))

def footer(canvas,doc):
    canvas.setStrokeColor(colors.HexColor('#BBBBBB'));canvas.line(42,39,A4[0]-42,39)
    canvas.setFillColor(colors.HexColor('#444444'));canvas.setFont('Helvetica',8)
    canvas.drawString(42,26,'Zippto Night Owl | Data analysis');canvas.drawRightString(A4[0]-42,26,str(doc.page))

def main():
    dn=read('day_night_unit_economics.csv').set_index('period'); day=dn.loc['Day'];night=dn.loc['Night']
    rep=read('night_repeat_rate.csv').iloc[0]; city=read('night_contribution_by_city.csv'); net=read('net_gmv_by_city.csv')
    ot=read('on_time_by_period.csv').set_index('period');refund=read('refund_rate_by_period.csv').set_index('period')
    quality=read('data_quality_before_after.csv'); audit=jread('phase1_audit_summary.json'); unit=jread('unit_economics_run_summary.json')
    effects=read('experiment_extended_effects.csv'); bal=read('experiment_randomization_checks.csv'); weeks=read('experiment_weekly_effects.csv'); novelty=read('experiment_novelty_test.csv')
    answers=read('business_question_queries.csv'); groups=read('experiment_group_economics.csv').set_index('experiment_group')
    bonus=read('bonus_daytime_behavior.csv'); fc=read('bonus_night_forecast.csv'); scores=read('bonus_forecast_backtest.csv')
    freq=effects.loc[effects.outcome.eq('Night orders per assigned user')].iloc[0]; cm=effects.loc[effects.outcome.eq('Variable contribution per assigned user')].iloc[0]
    best=city.sort_values('contribution_per_night_order',ascending=False).iloc[0]; worst=city.sort_values('contribution_per_night_order').iloc[0]
    share=100*night.orders/dn.orders.sum()
    page('Zippto Night Owl')
    p('Final analytical report | Data Analyst (Gen AI) - Build','small')
    h('1. Executive summary')
    p(f'The night service accounts for {pc(share)} of delivered orders since launch. Demand is evident, but its contribution is {money(night.contribution_per_order)} per order after allocated night-store costs. The total night contribution is {money(night.contribution_margin)}. The recommendation is to improve economics before expansion and avoid a blanket free-delivery policy.')
    p(f'The free-delivery experiment changes night orders per assigned customer by {fmt(freq.difference_t_minus_c,4)} ({pc(freq.relative_lift_percent)} relative lift), but changes variable contribution by {money(cm.difference_t_minus_c)} per assigned customer. Shared fixed costs are excluded from this experimental comparison.')
    h('2. Reporting scope and financial results')
    p('The full dataset covers 16 weeks. Post-launch means on or after 28 September 2026 at 00:00 IST. Night is 00:00-03:59 IST; all other hours are day. Delivered, unique, non-test orders are the order denominator. Refunds are separate negative events linked to original delivered orders.')
    table(['Metric','Day','Night'],[
        ['Delivered orders',fmt(day.orders,0),fmt(night.orders,0)],['Delivered GMV',money(day.gmv),money(night.gmv)],['Average order value',money(day.aov),money(night.aov)],['On-time delivery',pc(ot.loc['Day','on_time_percentage']),pc(ot.loc['Night','on_time_percentage'])],['Refunded GMV / GMV',pc(refund.loc['Day','refund_rate_percentage']),pc(refund.loc['Night','refund_rate_percentage'])],['Contribution / order',money(day.contribution_per_order),money(night.contribution_per_order)],['Total contribution',money(day.contribution_margin),money(night.contribution_margin)]],[.42,.29,.29])
    p(f'Of {fmt(rep.night_customers,0)} customers with a delivered night order, {fmt(rep.repeat_night_customers,0)} placed two or more ({pc(rep.night_repeat_rate_percentage)}). This measures repeat usage within the observed window, not fixed-horizon retention.')
    h('Data and source')
    p('Competition dataset v1.1. Source code and generated aggregate tables are in github.com/Peeyush1-lab/zippto-night-owl. This report is generated by notebooks/07_build_submission_report.py from the same CSVs used by the dashboard. No raw or customer-level data is included.','small')

    page('Data quality and unit economics')
    h('3. Cleaning decisions and counts')
    table(['Issue / population','Before','After','Treatment'],[[r.issue,fmt(r.before_count,0),fmt(r.after_count,0),r.fix] for r in quality.itertuples(index=False)],[.25,.115,.115,.52])
    p(f"The raw exact-duplicate audit counts {audit['exact_duplicate_rows']:,}; Phase 2 counts {unit['exact_duplicate_rows']:,} exact duplicates after adding normalized timestamps. These are stage-dependent subsets, not additive. Both workflows reconcile to {audit['surplus_rows_from_repeated_order_id']:,} surplus order IDs removed. Refunds and cancellations are retained in the event table but excluded from delivered-order counts.",'small')
    h('4. Contribution build-up')
    p('Net revenue = supplied gross margin rate x (GMV - discount) + delivery fee. Variable contribution = net revenue - hour-specific rider cost - packaging cost. Night contribution subtracts the fixed cost of enabled stores; day orders receive no night-store allocation. A complete store-night grid includes nights with no deliveries. Any unallocated zero-order store-night costs are deducted at aggregate level.')
    p(f"The grid contains {unit['store_nights_in_cost_grid']:,} store-nights across {unit['night_enabled_stores']} enabled stores, with {unit['zero_order_store_nights']} zero-order store-nights and {money(unit['total_fixed_night_store_cost_inr'])} fixed costs. The order-level filter cube reconciles to this canonical cost pool; its generation stops if zero-order costs exist.")
    table(['Metric','Day','Night'],[[label,money(day[k]),money(night[k])] for label,k in [('Net revenue','net_revenue'),('Rider cost','rider_cost'),('Packaging','packaging_cost'),('Allocated store cost','allocated_store_cost'),('Contribution','contribution_margin')]],[.42,.29,.29])

    page('City and hour-band performance')
    h('5. City-level financial results')
    c=net[['city','net_gmv','rank']].merge(city[['city','night_orders','contribution_margin','contribution_per_night_order']],on='city').sort_values('rank')
    table(['City','Net GMV (INR)','Night orders','Night contribution (INR)','Margin/order (INR)'],[[r.city,fmt(r.net_gmv),fmt(r.night_orders,0),fmt(r.contribution_margin),fmt(r.contribution_per_night_order)] for r in c.itertuples(index=False)],[.20,.23,.13,.25,.19])
    p(f'{best.city} is closest to break-even at {money(best.contribution_per_night_order)} per night order. {worst.city} has the lowest night margin per order ({money(worst.contribution_per_night_order)}). Net GMV is delivered GMV plus signed refunds.')
    h('Contribution per delivered order by hour band (INR)')
    hourly=read('unit_economics_by_city_hour.csv')
    bands=['00-03','04-05','06-11','12-17','18-21','22-23']
    matrix=hourly.pivot(index='city',columns='hour_band',values='contribution_per_order').reindex(columns=bands)
    table(['City']+bands,[[name]+[fmt(v) for v in row] for name,row in matrix.iterrows()],[.22]+[.13]*6)
    p('N/A denotes no observed orders in that band, not a zero contribution value. The older contribution_by_city_hour_band.csv uses a different daytime store allocation; this report and the dashboard use the canonical Phase 2 unit_economics_by_city_hour.csv.','small')
    h('Dashboard exploration')
    p('The Interactive Explorer filters city, hour band, week and experiment group. Orders, GMV, AOV, margin per order, night repeat rate and on-time percentage are recomputed from exact pre-aggregated slices. Drill-down shows the chosen dimension while retaining other filters. Distinct customer counts are not added across overlapping segments. Group margin includes allocated shared store costs and is descriptive; causal experiment margin uses variable contribution only.')

    for i in range(0,12,6):
        page(f'Business questions {i+1}-{min(i+6,12)}')
        p('The answer and executable pandas expression are generated together in notebooks/06_competition_analysis.py. Q2 and Q9 use the linked-refund aggregates computed in notebook 03; Q12 uses the assignment-level aggregate from notebook 04. Variable definitions are in the script.','small')
        table(['Question','Answer / unit','Query (Python / pandas)'],[[r.question+'. '+r.business_question,r.answer+' ('+r.unit+')',r.query] for r in answers.iloc[i:i+6].itertuples(index=False)],[.25,.31,.44],query_col=2)
        p('Full table and source definitions: outputs/business_question_queries.csv. The queries operate on validated data frames or canonical aggregates; they are not SQL.','small')

    page('Experiment results')
    h('6. Randomization and inference')
    p(f"Assigned customers: {fmt(groups.assigned_users.sum(),0)}; control {fmt(groups.loc['control','assigned_users'],0)}, free delivery {fmt(groups.loc['free_delivery','assigned_users'],0)}. Include customers with zero night orders. Eligible orders occur after assignment and launch. Date-only assignments are treated as midnight IST.")
    table(['Balance check','Control','Free delivery','p-value','Std. diff.'],[[r.check,fmt(r.control,4),fmt(r.free_delivery,4),pv(r.p_value_two_sided),fmt(r.standardized_difference,4)] for r in bal.itertuples(index=False)],[.38,.17,.17,.13,.15])
    for r in bal.itertuples(index=False):
        if pd.notna(r.note) and 'Common pre-treatment' in str(r.note):
            p(r.note,'small');break
    p('The sample-ratio check tests the expected 50:50 allocation; pre-period standardized differences and p-values are balance diagnostics, not proof of valid randomization.','small')
    h('Treatment effects (free delivery minus control)')
    table(['Outcome / unit','Control','Treatment','Difference','95% CI','p-value'],[[r.outcome+' ('+r.unit+')',fmt(r.control,4),fmt(r.free_delivery,4),fmt(r.difference_t_minus_c,4),f'{fmt(r.ci_95_lower,4)} to {fmt(r.ci_95_upper,4)}',pv(r.p_value_two_sided)] for r in effects.itertuples(index=False)],[.32,.125,.125,.12,.20,.11])
    p('Conversion is the percentage of assigned users with one or more eligible night orders; frequency is orders per assigned user. User means use Welch intervals and tests. Conditional frequency, AOV and margin/order are ratios of totals with customer-cluster delta-method standard errors. This avoids treating multiple orders from one randomized user as independent. Conditional frequency, AOV and margin/order reflect the observed purchasing mix, not an unconditional user-level causal effect. All intervals are nominal 95%; multiple endpoints are exploratory. Underflow indicates a p-value too small for numerical representation, not exactly zero.','small')

    page('Weekly experiment and additional analysis')
    h('7. Weekly frequency and novelty')
    wf=weeks.loc[weeks.outcome.eq('Orders per assigned user')].sort_values('week')
    table(['Week start','Control','Treatment','Difference','95% CI','p-value'],[[r.week_start_ist,fmt(r.control,4),fmt(r.free_delivery,4),fmt(r.difference_t_minus_c,4),f'{fmt(r.ci_95_lower,4)} to {fmt(r.ci_95_upper,4)}',pv(r.p_value_two_sided)] for r in wf.itertuples(index=False)],[.20,.14,.14,.15,.24,.13])
    n=novelty.iloc[0]
    if 'difference_t_minus_c' in n and pd.notna(n.difference_t_minus_c):
        p(f'Novelty contrast: later complete weeks average minus first complete week, compared between arms within the same cohort. Difference {fmt(n.difference_t_minus_c,4)} orders/user/week (95% CI {fmt(n.ci_95_lower,4)} to {fmt(n.ci_95_upper,4)}; p={pv(n.p_value_two_sided)}). A negative value indicates attenuation; this does not prove novelty, because demand and operations can also change.')
    else: p('Novelty contrast unavailable: insufficient complete weeks.')
    h('8. Bonus: daytime usage by night users')
    table(['Assigned-user cohort','Customers','Day orders/user post-launch','Day orders/user pre-launch','Day-active (%)'],[[r.cohort,fmt(r.assigned_customers,0),fmt(r.day_orders_per_customer,3),fmt(r.prelaunch_day_orders_per_customer,3),pc(r.postlaunch_day_active_percent)] for r in bonus.itertuples(index=False)],[.26,.17,.20,.20,.17])
    p('Night usage is self-selected; existing differences in pre-launch purchasing may confound this descriptive comparison. It does not establish a causal increase in daytime orders.','small')
    h('9. Bonus: four-week night demand forecast')
    selected=scores.loc[scores.selected.astype(str).str.lower().eq('true')].iloc[0]
    p(f'Compared last-week and trailing-four-week mean baselines using rolling one-week holdouts. Selected {selected.method.replace("_"," ")} (MAE {fmt(selected.rolling_one_week_mae,1)} orders over {int(selected.backtest_weeks)} holdouts). Held constant for four forecast weeks; this is a baseline, not a seasonal or causal model.')
    table(['Week start','Forecast night orders'],[[r.week_start,fmt(r.night_orders,0)] for r in fc.loc[fc.type.eq('Forecast')].itertuples(index=False)],[.5,.5])
    p('Only complete observed weeks are used. Limited history means no reliable calibrated four-week uncertainty interval.','small')

    page('Validation, limitations and AI judgment')
    h('10. Validation and limitations')
    p('The extension reconciles post-launch order totals, GMV and contribution to Phase 2, reconstructed experimental customer outcomes to Phase 4, and the grand-total night repeat count to Phase 3. Every grouping set in the dashboard cube reconciles additive financial totals independently. Query answers are computed from defined inputs, not manually copied from screenshots.')
    p('Contribution is not company-wide net profit. Additional capacity, expansion and overhead costs are not modeled; attribution of refunds is tied to the original order period. Cost assumptions are taken from the supplied competition cost sheet. Results are specific to the observed period. Date-only assignment times limit within-day exposure analysis. Randomization checks cannot rule out every source of bias.')
    h('11. AI assistance and judgment')
    p('AI assistance was used to draft Python scripts, suggest validation checks, structure the statistical analysis, help troubleshoot Streamlit and prepare report wording. The project owner ran the scripts locally and supplied terminal output, checked the dashboard in the browser and verified a fresh GitHub clone. The new extension must also be run and reviewed by the project owner before submission.')
    p('A specific incorrect AI suggestion was a broad PowerShell/Python encoding replacement that overwrote entire Plotly layout lines instead of just their currency symbols. It caused an IndentationError at line 263 of app.py. The code was repaired from the original layout and a backup, syntax compilation was rerun, and the dashboard was checked visually. A second error was Plotly treating hour labels as dates; the corrected chart uses categorical axes and explicit chronological labels.')
    p('The lesson is to make targeted code changes, preserve the original files, reconcile numeric outputs, and verify both syntax and actual rendered behavior. AI-generated recommendations are not evidence until checked against the dataset. The project owner should verify that this description matches their own work and explain each calculation during the walkthrough.')
    h('Reproduction and submission')
    p('Run notebooks/01_data_audit.py through notebooks/07_build_submission_report.py in order with the original dataset. Phase 4 writes a local-only customer outcome file. The public dashboard uses the committed aggregate tables and does not require raw data. A separate public deployment, incognito acceptance test and final submission are required; this report does not certify those external steps.')

    page('CFO recommendation memo')
    memo_start=len(story)-1
    p('To: Chief Financial Officer\nSubject: Decision on the Night Owl service','small')
    h('Decision')
    p(f'Do not expand the present night-service model or introduce blanket free delivery. Continue selectively and run a controlled improvement pilot in {best.city}.')
    h('Three pieces of evidence')
    p(f'1. Night contribution is {money(night.contribution_per_order)} per delivered order, totaling {money(night.contribution_margin)} since launch. Fixed night-store costs are {money(unit["total_fixed_night_store_cost_inr"])}.')
    p(f'2. Demand exists: {pc(share)} of orders are night orders and {pc(rep.night_repeat_rate_percentage)} of night customers placed at least two night orders. However, the repeat measure is not proof of long-term retention.')
    p(f'3. Free delivery lifted orders per assigned customer by {pc(freq.relative_lift_percent)}, but reduced variable contribution by {money(abs(cm.difference_t_minus_c))} per assigned customer (95% CI {money(cm.ci_95_lower)} to {money(cm.ci_95_upper)}). The additional demand did not offset the waiver in the observed experiment.')
    h('Next steps and risks')
    p(f'Investigate avoidable rider and store costs in the most loss-making locations, starting with {worst.city} and Gurugram. Test a minimum basket threshold or targeted offers against a randomized control in {best.city}. Maintain on-time delivery and refund-rate guardrails.')
    p('Require sustained non-negative night contribution per order and positive incremental variable contribution per assigned customer before expansion. Finance should verify which fixed costs are avoidable and whether additional capacity is needed. Risks include selection bias in repeat usage, promotional novelty, seasonality, capacity constraints and assignment timing. No additional expansion budget is estimated.')
    p('The full-service margin includes allocated night-store costs; the experiment comparison excludes shared fixed costs. The decision should be revisited after a controlled pilot.','small')
    memo_story=deepcopy(story[memo_start:])
    doc=SimpleDocTemplate(str(REPORT),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=40,bottomMargin=54,title='Zippto Night Owl - Final Analytical Report',author='Zippto Night Owl project')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    memo=REPORT.with_name('CFO_Recommendation_Memo.pdf')
    SimpleDocTemplate(str(memo),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=40,bottomMargin=54,title='CFO recommendation memo').build(memo_story,onFirstPage=footer,onLaterPages=footer)
    print(f'Created combined report with CFO memo: {REPORT}')
    print(f'Created matching standalone memo: {memo}')

if __name__=='__main__':main()
