import pandas as pd, glob
S="C:/Users/Uudus/Downloads/Hackathon/"
inv=pd.concat([pd.read_csv(f,dtype=str,encoding='utf-8-sig').assign(src=f[-8:-4]) for f in sorted(glob.glob(S+'invitations-*.csv'))])
g=inv.groupby('src').agg(lots=('Урилгын дугаар','size'),tenders=('Тендерийн код','nunique'),
  win=('Ялагчийн регистр',lambda s:s.notna().sum()),part=('Оролцогчдын регистр',lambda s:s.notna().sum()),
  amt=('Гэрээний дүн',lambda s:s.notna().sum()),nb=('Оролцогчийн тоо',lambda s:s.notna().sum()))
print(g)
p=inv[inv['Оролцогчдын регистр'].notna()]
print('tenders with participants', p['Тендерийн код'].nunique())
print(p['Оролцогчийн тоо'].value_counts().head(10).to_string())
n=p['Оролцогчдын регистр'].str.split(';').map(len)
print('parsed vs stated count equal', (n==pd.to_numeric(p['Оролцогчийн тоо'],errors='coerce')).mean())
print(inv[inv['Ялагчийн регистр'].notna()][['Гэрээний дүн','Нийт төсөв','Гэрээний огноо','Гэрээ байгуулсан']].head(5).to_string())
print(pd.to_numeric(inv['Гэрээний дүн'],errors='coerce').describe())
print('sample regs', inv['Оролцогчдын регистр'].dropna().head(3).tolist())
print(inv['Аймаг/хот'].value_counts().head(25).to_string())
