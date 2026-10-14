from urllib.parse import urlencode


def selected_items(request):
    return list(dict.fromkeys(request.query_params.getlist("item_seq")))


def selection_url(path, selected):
    query = urlencode([("item_seq", item) for item in selected])
    return path + ("?" + query if query else "")
