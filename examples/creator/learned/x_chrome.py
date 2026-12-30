import re

STEPS = [
    {'follow': 'header nav a[data-testid=AppTabBar_Profile_Link]', 'origin': 'https://x.com'},
    {'read': {
        'edit': ['main [data-testid=primaryColumn] a[data-testid=editProfileButton]', 'href'],
        'identity': ['main [data-testid=primaryColumn] [data-testid=UserName]', 'text'],
        'name': ['main [data-testid=primaryColumn] h2:not(section h2):has(+ div)', 'text'],
        'posts': ['main [data-testid=primaryColumn] h2:not(section h2) + div', 'text'],
        'following': ['main [data-testid=primaryColumn] a[href$="/following"]:not(section a)', 'text'],
        'followers': ['main [data-testid=primaryColumn] a[href$="/verified_followers"]:not(section a)', 'text'],
        'banner': ['main [data-testid=primaryColumn] a[href$="/header_photo"] img[src*=profile_banners]', 'src'],
    }},
]


def act(ui, task):
    data = ui.view()['data']
    route = re.fullmatch(r'/([A-Za-z0-9_]+)/?', data.get('path', ''))
    banner = re.fullmatch(r'https://pbs\.twimg\.com/profile_banners/([0-9]+)/[0-9]+/[0-9]+x[0-9]+', data.get('banner', ''))
    name = data.get('name', '').strip()
    if not route or not banner or not name or not data.get('edit'):
        return None
    username = route.group(1)
    identity = data.get('identity', '').strip()
    if not identity.startswith(name) or not identity.lower().endswith('@' + username.lower()):
        return None
    result = {'account_id': banner.group(1), 'username': username, 'name': name}
    for field, label in [('followers', '关注者'), ('following', '正在关注'), ('posts', '帖子')]:
        match = re.fullmatch(r'([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)\s*' + label, data.get(field, '').strip())
        if not match:
            return None
        result[field] = int(match.group(1).replace(',', ''))
    return [result]
