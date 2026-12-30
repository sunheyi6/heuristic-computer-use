import re


def act(ui, task):
    home = ui.view()
    targets = [
        c for c in home["controls"]
        if c["role"] == "link" and c["name"] == "2" and "Next" in c["context"].split()
    ]
    if len(targets) != 1:
        return None
    target = targets[0]
    ui.follow(target["ref"])
    page = ui.view()
    if page["url"] != target["href"] or not re.search(r"\bPage 2\b", page["title"]):
        return None

    posts = []
    seen = set()
    controls = page["controls"]
    for i, date in enumerate(controls):
        if date["role"] != "link" or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date["name"]):
            continue
        if i == 0:
            return None
        heading = controls[i - 1]
        title = heading["name"]
        url = heading["href"]
        if (
            heading["role"] != "link" or not title.strip()
            or url != date["href"] or not url.startswith(home["url"]) or url in seen
            or not date["context"].startswith(title + "\n" + date["name"])
        ):
            return None
        posts.append({"title": title, "url": url})
        seen.add(url)
        if len(posts) == 5:
            return posts
    return None
