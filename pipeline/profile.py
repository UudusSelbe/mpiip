import duckdb
S="C:/Users/Uudus/Downloads/Hackathon/"
c=duckdb.connect()
def q(s):
    print(">>",s[:150]); print(c.sql(s)); 
q(f"create view inv as select * from read_csv('{S}invitations-*.csv', header=true, all_varchar=true, filename=true)")
q("select count(*), count(distinct \"Тендерийн код\"), count(distinct \"Урилгын дугаар\") from inv")
q("select \"Тендерийн он\" y, count(*), count(distinct \"Тендерийн код\") from inv group by 1 order by 1")
q("select \"Төлөв\", count(*) from inv group by 1 order by 2 desc")
q("select \"Худалдан авах арга\", count(*) from inv group by 1 order by 2 desc")
q("select \"Төрөл\", count(*) from inv group by 1 order by 2 desc")
q("select \"Оролцогчийн тоо\", count(*) from inv group by 1 order by 2 desc limit 12")
q("select count(*) filter (where \"Ялагчийн регистр\" is not null) w, count(*) filter (where \"Оролцогчдын регистр\" is not null) p, count(*) filter (where \"Гэрээний дүн\" is not null) amt, count(*) filter(where \"Нийт төсөв\" is not null) bud from inv")
q("select \"Ялагчийн регистр\",\"Оролцогчдын регистр\",\"Оролцогчийн тоо\",\"Гэрээний дүн\",\"Нийт төсөв\",\"Баталгааны дүн\",\"Валют\",\"Гэрээний тоо\" from inv where \"Оролцогчдын регистр\" like '%;%' limit 8")
q("select \"Валют\", count(*) from inv group by 1")
