import re


def act(ui, task):
    home = ui.view()
    targets = [
        link for link in home["controls"]
        if link["role"] == "link" and link["name"] == "2"
        and re.search(r"\b(?:next|older)\b", link["context"], re.I)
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
    date = r"\d{4}-\d{2}-\d{2}"
    for i, heading in enumerate(controls):
        if heading["role"] != "link" or re.fullmatch(date, heading["name"]):
            continue
        title = heading["name"]
        url = heading["href"]
        following = controls[i + 1] if i + 1 < len(controls) else None
        if following and following["role"] == "link" and re.fullmatch(date, following["name"]):
            if (url != following["href"]
                    or not following["context"].startswith(title + "\n" + following["name"])):
                return None
        else:
            lines = heading["context"].splitlines()
            if (len(lines) < 2 or lines[0] != title
                    or not re.search(r"\b" + date + r"$", lines[1])):
                continue
        if not title.strip() or not url.startswith(home["url"]) or url in seen:
            return None
        posts.append({"title": title, "url": url})
        seen.add(url)
        if len(posts) == 5:
            return posts
    return None
