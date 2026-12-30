FIELDS = {
    "account_id": "user.id",
    "username": "user.screen_name",
    "name": "user.name",
    "followers": "user.followers",
    "following": "user.following",
    "posts": "user.statuses",
}


def act(ui, task):
    row = ui.view()["data"]
    if row["account_id"] != task["id"]:
        return None
    if any(type(row[k]) is not str or not row[k].strip() for k in ("username", "name")):
        return None
    if row["username"].startswith("@"):
        return None
    if any(type(row[k]) is not int or row[k] < 0 for k in ("followers", "following", "posts")):
        return None
    return [row]
