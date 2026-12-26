"""Smoke-test public dashboard pages and the four Explorer filters with Streamlit AppTest."""
from pathlib import Path
import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
PAGES=['Executive Overview','Day vs Night','City Performance','Customer Behaviour','Free-Delivery Experiment','Interactive Explorer','Additional Analysis']


def verify(at, description):
    if len(at.exception):
        raise RuntimeError(f'{description}: '+ '; '.join(x.message for x in at.exception))
    if len(at.error):
        raise RuntimeError(f'{description}: '+ '; '.join(x.value for x in at.error))
    print('PASS:',description)


def main():
    at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=90).run()
    for page in PAGES:
        at.sidebar.radio[0].set_value(page).run()
        verify(at,page)
    at.sidebar.radio[0].set_value('Interactive Explorer').run()
    cube=pd.read_csv(ROOT/'outputs/dashboard_filter_cube.csv')
    dims=['city','hour_band','week','experiment_group']
    leaf=cube.loc[cube[dims].ne('All').all(axis=1)&cube.orders.gt(0)].iloc[0]
    for dim in dims:
        widget=at.selectbox(key='explorer_'+dim)
        widget.set_value(leaf[dim]).run()
        verify(at,'Explorer filter: '+dim+' = '+str(leaf[dim]))
    expected=int(leaf.orders)
    found=next((m for m in at.metric if m.label=='Orders'),None)
    if found is None or int(str(found.value).replace(',',''))!=expected:
        raise RuntimeError('Filtered KPI does not match exact cube slice.')
    print('PASS: all four simultaneous filters match the aggregate order count:',expected)
    print('Smoke tests finished. Browser visuals and public incognito link still require review.')

if __name__=='__main__': main()
