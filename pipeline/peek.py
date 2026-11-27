import pandas as pd, glob
S="C:/Users/Uudus/Downloads/Hackathon/"
inv=pd.concat([pd.read_csv(f,dtype=str,encoding='utf-8-sig').assign(src=f[-8:-4]) for f in sorted(glob.glob(S+'invitations-*.csv'))])
print(inv.shape, inv['Тендерийн код'].nunique())
for c in ['Тендерийн он','Төлөв','Худалдан авах арга','Төрөл','Валют','Гэрээ байгуулсан','Санхүүжилт']:
    print('\n##',c); print(inv[c].value_counts(dropna=False).head(12).to_string())
print(inv.notna().mean().round(3).to_string())
x=inv[inv['Оролцогчдын регистр'].str.contains(';',na=False)][['Урилгын дугаар','Ялагчийн регистр','Оролцогчдын регистр','Оролцогчийн тоо','Гэрээний дүн','Нийт төсөв','Гэрээний тоо']].head(6)
print(x.to_string())
print(inv[['Нийт төсөв','Тухайн жилийн төсөв']].head(10).to_string())
print('dup invitation numbers', inv['Урилгын дугаар'].duplicated().sum(), 'dup across src', inv.duplicated(['Урилгын дугаар','Ялагчийн регистр']).sum())
t=pd.concat([pd.read_csv(f,dtype=str,encoding='utf-8-sig') for f in sorted(glob.glob(S+'tenders_*.csv'))])
print(t.shape, t.tenderCode.nunique(), t.invitationNumber.nunique())
print(t.docStatusName.value_counts().head(15).to_string()); print(t.ruleName.value_counts().to_string())
print('inv codes in tenders', inv['Урилгын дугаар'].isin(t.invitationNumber).mean())
