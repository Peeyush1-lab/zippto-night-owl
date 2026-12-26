"""Build answer queries, a privacy-preserving filter cube and optional bonus analyses.
Run after 01-05. No customer IDs or order-level data are exported.
"""
from itertools import combinations
from pathlib import Path
import importlib.util
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs'
RAW = ROOT / 'data/raw'
PROC = ROOT / 'data/processed'
# Share the timestamp parser with the extended experiment script.
spec = importlib.util.spec_from_file_location('extended', Path(__file__).with_name('05_extended_experiment.py'))
extended = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extended)
LAUNCH = extended.LAUNCH
DIMS = ['city', 'hour_band', 'week', 'experiment_group']
ALL = 'All'
BANDS = ['00-03','04-05','06-11','12-17','18-21','22-23']


def csv(path, **kwargs):
    return pd.read_csv(path, **kwargs)


def output(name):
    return csv(OUT / name)


def ids(path, columns=None):
    d = csv(path, usecols=columns, dtype={'customer_id':'string', 'order_id':'string'})
    for col in ('order_id','customer_id'):
        if col in d:
            d[col] = d[col].str.strip()
            if d[col].isna().any() or d[col].eq('').any():
                raise ValueError(f'Missing {col} in {path.name}')
    return d


def check_close(actual, expected, label):
    if not np.allclose(actual, expected, rtol=0, atol=1e-5):
        raise ValueError(f'{label}: expected {expected}, got {actual}. Rerun upstream scripts if inputs are stale.')


def base_orders():
    cols = ['order_id','customer_id','city','created_at_ist','hour_band','gmv','net_revenue','rider_cost','store_cost_per_order','contribution_before_zero_order_cost','promised_minutes','delivered_minutes']
    d = ids(PROC / 'delivered_orders_since_launch.csv', cols)
    d['created_at_ist'] = extended.timestamps(d.created_at_ist)
    if d.order_id.duplicated().any() or d.created_at_ist.lt(LAUNCH).any():
        raise ValueError('Phase 2 processed file is not the canonical unique post-launch order population.')
    d['hour_band'] = d.hour_band.astype(str).str.strip()
    if not set(d.hour_band).issubset(BANDS):
        raise ValueError(f'Unexpected hour bands: {d.hour_band.unique()}')
    d['night'] = d.created_at_ist.dt.hour.lt(4)
    d['period'] = np.where(d.night, 'Night', 'Day')
    d['week'] = ((d.created_at_ist.dt.normalize() - LAUNCH).dt.days // 7 + 1).map(lambda x: f'W{x:02d}')
    numeric = ['gmv','net_revenue','rider_cost','store_cost_per_order','contribution_before_zero_order_cost','promised_minutes','delivered_minutes']
    for col in numeric:
        d[col] = pd.to_numeric(d[col], errors='raise')
    if not np.isfinite(d[numeric]).all().all():
        raise ValueError('Missing/non-finite financial or delivery values.')
    d['on_time'] = d.delivered_minutes.le(d.promised_minutes).astype(int)
    a = ids(RAW/'experiment_assignment.csv',['customer_id','experiment_group','assigned_at'])
    a['experiment_group'] = a.experiment_group.astype(str).str.strip().str.lower().str.replace('-', '_').str.replace(' ', '_').replace({'treatment':'free_delivery','freedelivery':'free_delivery'})
    if a.customer_id.duplicated().any() or set(a.experiment_group) != {'control','free_delivery'}:
        raise ValueError('Invalid assignment population.')
    a['assigned_at_ist'] = extended.timestamps(a.assigned_at)
    d = d.merge(a[['customer_id','experiment_group','assigned_at_ist']],on='customer_id',how='left',validate='many_to_one')
    d['experiment_group'] = d.experiment_group.fillna('unassigned')
    d.loc[d.assigned_at_ist.notna() & d.created_at_ist.lt(d.assigned_at_ist),'experiment_group'] = 'pre_assignment'
    # A filter cube can allocate shared costs of actual orders. Zero-order store
    # costs cannot be assigned to a group without an arbitrary assumption.
    # The validated dataset has none; fail explicitly if that changes.
    summary=json.loads((OUT/'unit_economics_run_summary.json').read_text(encoding='utf-8'))
    if summary['zero_order_store_nights'] != 0 or abs(summary['zero_order_store_night_cost_inr'])>1e-6:
        raise ValueError('Zero-order store costs exist. Extend cube to account for them before publishing.')
    d['contribution'] = d.contribution_before_zero_order_cost
    check_close(d.store_cost_per_order.sum(),summary['total_fixed_night_store_cost_inr'],'Fixed cost pool')
    canonical = output('day_night_unit_economics.csv').set_index('period')
    for period, sub in d.groupby('period'):
        check_close([len(sub),sub.gmv.sum(),sub.contribution.sum()],canonical.loc[period,['orders','gmv','contribution_margin']].astype(float),period+' totals')
    return d, a


def build_cube(d):
    """Each grouping set is recomputed from orders; distinct counts are never summed.
    Single-select filters include All, so each possible slice has exact denominators.
    """
    rows=[]
    for n in range(len(DIMS)+1):
        for subset in combinations(DIMS,n):
            keys=list(subset)
            x=d if keys else d.assign(_all='All')
            group_keys=keys or ['_all']
            agg=x.groupby(group_keys,as_index=False,observed=True).agg(
                orders=('order_id','size'),gmv=('gmv','sum'),contribution=('contribution','sum'),
                on_time_orders=('on_time','sum'),night_orders=('night','sum'),
                net_revenue=('net_revenue','sum'),rider_cost=('rider_cost','sum'),
                allocated_store_cost=('store_cost_per_order','sum'))
            night=x.loc[x.night]
            counts=night.groupby(group_keys+['customer_id'],as_index=False,observed=True).size()
            counts['repeat']=counts['size'].ge(2).astype(int)
            repeats=counts.groupby(group_keys,as_index=False,observed=True).agg(night_customers=('customer_id','size'),repeat_night_customers=('repeat','sum'))
            agg=agg.merge(repeats,on=group_keys,how='left',validate='one_to_one')
            agg[['night_customers','repeat_night_customers']]=agg[['night_customers','repeat_night_customers']].fillna(0).astype(int)
            for col in DIMS:
                if col not in keys: agg[col]=ALL
            rows.append(agg.drop(columns=['_all'],errors='ignore'))
    cube=pd.concat(rows,ignore_index=True)
    if cube.duplicated(DIMS).any(): raise ValueError('Nonunique cube rows')
    cube['aov']=cube.gmv/cube.orders
    cube['margin_per_order']=cube.contribution/cube.orders
    cube['on_time_percent']=100*cube.on_time_orders/cube.orders
    cube['repeat_percent']=100*cube.repeat_night_customers/cube.night_customers.replace(0,np.nan)
    total=cube.loc[cube[DIMS].eq(ALL).all(axis=1)].iloc[0]
    rep=output('night_repeat_rate.csv').iloc[0]
    check_close([total.orders,total.night_customers,total.repeat_night_customers],[len(d),rep.night_customers,rep.repeat_night_customers],'Explorer totals')
    # Every grouping set must reconcile additive metrics to the grand total.
    for n in range(len(DIMS)+1):
        for subset in combinations(DIMS,n):
            mask=pd.Series(True,index=cube.index)
            for col in DIMS: mask &= cube[col].ne(ALL) if col in subset else cube[col].eq(ALL)
            check_close(cube.loc[mask,['orders','gmv','contribution']].sum().to_numpy(float),total[['orders','gmv','contribution']].to_numpy(float),'Cube '+str(subset))
    return cube[DIMS+[c for c in cube if c not in DIMS]].sort_values(DIMS)


def build_answers(d,a):
    """Executable pandas expressions, evaluated here on named inputs. Q2/Q9 reuse
    Phase 3's original-order linked refund aggregates rather than reallocate refunds.
    """
    full=ids(PROC/'delivered_orders_clean.csv',['order_id','customer_id','created_at_ist','gmv'])
    raw=ids(RAW/'orders.csv',['order_id','created_at'])
    city=output('net_gmv_by_city.csv')
    refunds=output('refund_rate_by_period.csv')
    groups=output('experiment_group_economics.csv')
    tests=output('experiment_statistical_test.csv')
    night=d.loc[d.night]
    # Each query uses the exact variables constructed above. The same expression
    # is evaluated in a restricted namespace and saved beside its result.
    definitions=[
      ('Q1','Clean delivered orders, all 16 weeks','full.order_id.nunique()','orders'),
      ('Q2','Net GMV by city since launch, ranked','city.assign(net_gmv=city.delivered_gmv+city.refund_gmv).sort_values("net_gmv",ascending=False).set_index("city").net_gmv','INR'),
      ('Q3','Night share of delivered orders','100*d.night.mean()','%'),
      ('Q4','Average order value by period','d.groupby("period").gmv.mean()','INR/order'),
      ('Q5','On-time delivery by period','100*d.groupby("period").on_time.mean()','%'),
      ('Q6','Contribution margin per order by period','d.groupby("period").contribution.mean()','INR/order'),
      ('Q7','Lowest city contribution per night order','night.groupby("city").contribution.mean().nsmallest(1)','INR/order'),
      ('Q8','Night repeat rate','100*night.groupby("customer_id").order_id.size().ge(2).mean()','%'),
      ('Q9','Refund GMV rate by original order period','100*refunds.set_index("period").refunded_gmv.abs()/refunds.set_index("period").delivered_gmv','%'),
      ('Q10','Duplicate surplus rows removed','raw.order_id.duplicated().sum()','rows'),
      ('Q11','Raw UTC timestamp rows','raw.created_at.astype(str).str.strip().str.contains(r"(?:Z|\\+00:00)$",regex=True).sum()','rows'),
      ('Q12','Night orders per assigned user and relative lift','groups.set_index("experiment_group").delivered_night_orders/groups.set_index("experiment_group").assigned_users','orders/user; lift %'),
    ]
    env={'full':full,'raw':raw,'city':city,'refunds':refunds,'groups':groups,'d':d,'night':night,'str':str}
    out=[]
    for q,label,query,unit in definitions:
        value=eval(query,{'__builtins__':{}},env)  # Only fixed expressions in this source file, never user input.
        if q=='Q12':
            # Explicitly include the relative lift calculation in the answer/query.
            ratio=value
            lift=100*(ratio['free_delivery']/ratio['control']-1)
            check_close(lift,tests.loc[tests.outcome.eq('delivered_night_orders_per_assigned_customer'),'relative_lift_percent'].iloc[0],'Q12 lift')
            answer=f'Control {ratio.control:.4f}; free delivery {ratio.free_delivery:.4f}; lift {lift:.2f}%'
            query = 'ratio = ' + query + '; lift = 100*(ratio["free_delivery"]/ratio["control"]-1)'
        elif isinstance(value,pd.Series):
            answer='; '.join(f'{k}: {v:,.2f}' for k,v in value.items())
        else:
            answer=f'{value:,.0f}' if q in ('Q1','Q10','Q11') else f'{value:,.2f}'
        out.append({'question':q,'business_question':label,'answer':answer,'unit':unit,'query':query,'source':{'Q1':'Phase 1 cleaned full orders','Q2':'Phase 3 linked refund aggregates','Q9':'Phase 3 linked refund aggregates','Q10':'Raw orders','Q11':'Raw orders','Q12':'Phase 4 assignment outcomes'}.get(q,'Canonical Phase 2 post-launch delivered orders')})
    # Reconcile answer-level counts and underlying independent aggregations.
    audit=json.loads((OUT/'phase1_audit_summary.json').read_text(encoding='utf-8'))
    check_close(full.order_id.nunique(),audit['clean_delivered_orders'],'Q1')
    check_close(raw.order_id.duplicated().sum(),audit['surplus_rows_from_repeated_order_id'],'Q10')
    check_close(raw.created_at.astype(str).str.strip().str.contains(r'(?:Z|\+00:00)$',regex=True).sum(),audit['utc_timestamp_rows'],'Q11')
    check_close(city.net_gmv,city.delivered_gmv+city.refund_gmv,'Q2')
    check_close(d.groupby('period').on_time.mean().sort_index()*100,output('on_time_by_period.csv').set_index('period').on_time_percentage.sort_index(),'Q5')
    return pd.DataFrame(out), full


def bonus(d,full,a):
    # Descriptive cohort comparison, restricted to all assigned customers.
    post=d.groupby('customer_id').agg(day_orders=('night',lambda s:(~s).sum()),night_orders=('night','sum'))
    pre=full.copy(); pre['created_at_ist']=extended.timestamps(pre.created_at_ist)
    pre=pre.loc[pre.created_at_ist.lt(LAUNCH)&pre.created_at_ist.dt.hour.ge(4)].groupby('customer_id').size().rename('pre_day_orders')
    cohort=a[['customer_id']].merge(post,on='customer_id',how='left').merge(pre,on='customer_id',how='left').fillna(0)
    cohort['night_user']=cohort.night_orders.gt(0)
    rows=[]
    for flag,sub in cohort.groupby('night_user'):
        rows.append({'cohort':'Night users' if flag else 'No night orders','assigned_customers':len(sub),'day_orders_per_customer':sub.day_orders.mean(),'prelaunch_day_orders_per_customer':sub.pre_day_orders.mean(),'postlaunch_day_active_percent':100*sub.day_orders.gt(0).mean()})
    customer=pd.DataFrame(rows)
    # Complete calendar weeks only. Compare simple baselines on expanding history.
    last=d.created_at_ist.max().normalize()
    complete=(last-LAUNCH).days//7+int((last-LAUNCH).days%7==6)
    if complete<5: raise ValueError('Insufficient complete weeks for forecast backtest')
    dates=pd.date_range(LAUNCH,periods=complete,freq='7D')
    counts=d.loc[d.night].groupby('week').size().reindex([f'W{i:02d}' for i in range(1,complete+1)],fill_value=0).to_numpy(float)
    back=[]
    for i in range(4,len(counts)):
        back.append({'week_start':dates[i].date().isoformat(),'actual':counts[i],'last_week':counts[i-1],'trailing_4_week_mean':counts[i-4:i].mean()})
    back=pd.DataFrame(back)
    mae={m:float((back[m]-back.actual).abs().mean()) for m in ['last_week','trailing_4_week_mean']}
    method=min(mae,key=mae.get)
    prediction=counts[-1] if method=='last_week' else counts[-4:].mean()
    forecast=pd.DataFrame([{'week_start':date.date().isoformat(),'type':'Observed','night_orders':int(v),'method':'Actual'} for date,v in zip(dates,counts)]+[{'week_start':(LAUNCH+pd.Timedelta(days=7*(complete+i))).date().isoformat(),'type':'Forecast','night_orders':prediction,'method':method} for i in range(4)])
    score=pd.DataFrame([{'method':m,'rolling_one_week_mae':v,'backtest_weeks':len(back),'selected':m==method} for m,v in mae.items()])
    return customer,forecast,score,back


def quality():
    raw=csv(RAW/'orders.csv',usecols=['city','created_at','is_test','status','order_id'])
    dedup=csv(PROC/'orders_deduplicated.csv',usecols=['city','city_raw','created_at_ist','is_test','status','order_id'])
    full=csv(PROC/'delivered_orders_clean.csv',usecols=['order_id'])
    audit=json.loads((OUT/'phase1_audit_summary.json').read_text(encoding='utf-8'))
    canonical={'Bengaluru','Mumbai','Gurugram','Hyderabad'}
    rows=[('Order rows',len(raw),len(dedup),'One canonical event per order ID; prefer app source after checking IST timestamps.'),
          ('Duplicate surplus',int(raw.order_id.duplicated().sum()),int(dedup.order_id.duplicated().sum()),'Removed duplicate surplus, not the number of all rows in duplicate groups.'),
          ('Noncanonical city labels',int((~raw.city.isin(canonical)).sum()),int((~dedup.city.isin(canonical)).sum()),'Trim, case-fold, map aliases; after count uses deduplicated events.'),
          ('UTC timestamps needing conversion',audit['utc_timestamp_rows'],int((~dedup.created_at_ist.astype(str).str.endswith('+05:30')).sum()),'Normalize to IST; midnight selection uses IST, not UTC.'),
          ('Test orders',audit['raw_test_order_rows'],0,'900 after deduplication; excluded from final delivered population.'),
          ('Refund events',int(raw.status.astype(str).str.upper().eq('REFUNDED').sum()),audit['refund_rows_after_deduplication'],'Retain separate signed refund events; zero in delivered order denominator.'),
          ('Cancelled events',int(raw.status.astype(str).str.upper().eq('CANCELLED').sum()),audit['cancelled_rows_after_deduplication'],'Exclude cancellations from delivered denominator.'),
          ('Delivered rows',audit['delivered_after_deduplication_before_test_filter'],len(full),'After deduplication before test filter -> clean delivered orders.')]
    return pd.DataFrame(rows,columns=['issue','before_count','after_count','fix'])


def main():
    d,a=base_orders()
    cube=build_cube(d)
    answers,full=build_answers(d,a)
    customer,forecast,score,back=bonus(d,full,a)
    result={'dashboard_filter_cube.csv':cube,'business_question_queries.csv':answers,'data_quality_before_after.csv':quality(),'bonus_daytime_behavior.csv':customer,'bonus_night_forecast.csv':forecast,'bonus_forecast_backtest.csv':score,'bonus_forecast_backtest_detail.csv':back}
    for filename,df in result.items():
        df.to_csv(OUT/filename,index=False)
        print(f'{filename}: {len(df):,} aggregate rows')
    print('\nANSWERS\n'+answers[['question','answer']].to_string(index=False))
    print('\nBONUS\n'+customer.to_string(index=False)+'\n'+score.to_string(index=False))
    print('Reconciled all filter grouping sets, repeat counts, cost pool and key question outputs.')

if __name__=='__main__': main()
