import re
import json
from database import SessionLocal, init_db, Article

init_db()
db = SessionLocal()

# Check agar database mein pehle se data hai
if db.query(Article).count() > 0:
    print("Articles pehle se MySQL mein maujood hain!")
else:
    with open("../frontend/script.js", "r", encoding="utf-8") as f:
        js_content = f.read()

    # script.js se individual article objects extract karna
    pattern = re.compile(
        r'category:\s*"(.*?)".*?'
        r'subTag:\s*"(.*?)".*?'
        r'tagClass:\s*"(.*?)".*?'
        r'title:\s*"(.*?)".*?'
        r'desc:\s*"(.*?)".*?'
        r'img:\s*"(.*?)".*?'
        r'readTime:\s*"(.*?)".*?'
        r'fullBody:\s*`(.*?)`',
        re.DOTALL
    )

    matches = pattern.findall(js_content)
    for m in matches:
        article = Article(
            category=m[0],
            subTag=m[1],
            tagClass=m[2],
            title=m[3].replace('\\"', '"'),
            desc=m[4].replace('\\"', '"'),
            img=m[5],
            readTime=m[6],
            fullBody=m[7].strip(),
            newsletter_url=None
        )
        db.add(article)

    db.commit()
    print(f"Success! {len(matches)} articles MySQL database mein save ho gaye.")

db.close()