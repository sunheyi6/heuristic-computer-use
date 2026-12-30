FIELDS = {
    'code': 'code',
    'account_id': 'user.id',
    'username': 'user.screen_name',
    'name': 'user.name',
    'followers': 'user.followers',
    'following': 'user.following',
    'posts': 'user.statuses',
}


def act(ui, task):
    data = ui.view()['data']
    if not isinstance(data, dict) or data.get('code') != 200:
        return None
    account_id = data.get('account_id')
    if not isinstance(account_id, str) or not account_id.isascii() or not account_id.isdigit() or account_id != task.get('id'):
        return None
    username = data.get('username')
    name = data.get('name')
    if not isinstance(username, str) or not username.isascii() or not username.replace('_', 'a').isalnum():
        return None
    if not isinstance(name, str) or not name.strip():
        return None
    row = {'account_id': account_id, 'username': username, 'name': name}
    for field in ('followers', 'following', 'posts'):
        value = data.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return None
        row[field] = value
    return [row]
