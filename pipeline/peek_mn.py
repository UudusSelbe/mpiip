import pandas as pd, glob, duckdb
F=["MN-2019.csv","MN-2020.csv","MN-2021.csv","MN-2022.csv","MN-2023.csv","MN-2024-hybrid.csv"]
D="C:/Users/Uudus/Downloads/"
fr=[]
for f in F:
    d=pd.read_csv(D+f,dtype=str,encoding='utf-8-sig'); d['src']=f; fr.append(d)
    print(f, d.shape, list(d.columns)[:3] if f!='MN-2019.csv' else '')
x=pd.concat(fr,ignore_index=True)
print('cols', list(x.columns))
print(x.groupby('src').agg(rows=('tender_id','size'),tenders=('tender_id','nunique'),codes=('tender_code','nunique'),
  reg=('register_number',lambda s:s.notna().mean()),bidname=('bidder_name',lambda s:s.notna().mean()),
  amt=('bid_amount',lambda s:s.notna().mean()),sub=('subtender_id',lambda s:s.notna().mean())))
print(x.bidder_status.value_counts().head(12).to_string())
print(x.status.value_counts().head(8).to_string())
print(x.procurement_method.value_counts(dropna=False).head(8).to_string())
print(x.tender_code.dropna().sample(8,random_state=1).tolist())
c=duckdb.connect('data/mpiip.duckdb',read_only=True)
lots=set(c.sql("select lot_no from lots").df().lot_no); tc=set(c.sql("select tender_code from lots").df().tender_code)
x['in_lot']=x.tender_code.isin(lots); x['in_tc']=x.tender_code.isin(tc)
x['tc2']=x.tender_code.str.split('/').str[:2].str.join('/')
x['in_tc2']=x.tc2.isin(tc)
print(x.groupby('src')[['in_lot','in_tc','in_tc2']].mean())
print(x.bid_amount_disclosed.value_counts(dropna=False).to_string())
print(x.data_source.value_counts(dropna=False).to_string())
print(x.groupby('src').register_number.apply(lambda s:s.notna().mean()))
print(x[['tender_code','subtender_number','subtender_id','subtender_source_id','subtender_name']].dropna(subset=['subtender_number']).head(5).to_string())
y=x[x.src=='MN-2024-hybrid.csv']; print(y.tender_code.str.count('/').value_counts())
print('reg looks', x.register_number.dropna().str.len().value_counts().head(5).to_dict())
print(x.bid_amount.dropna().head(5).tolist(), pd.to_numeric(x.bid_amount,errors='coerce').describe())
g=x[x.bidder_name.notna()].groupby(['src','tender_id','subtender_id'],dropna=False).size(); print('rows per lot', g.describe())
