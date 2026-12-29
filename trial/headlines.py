from email.utils import parsedate_to_datetime


def rss_items(rss, now, max_age):
    seen = set()
    for item in rss.findall(".//item"):
        title = item.findtext("title")
        published = item.findtext("pubDate")
        if not title or not published or title in seen:
            continue
        try:
            date = parsedate_to_datetime(published)
            if date.tzinfo is None:
                continue
            ts = int(date.timestamp())
        except (ValueError, TypeError, OverflowError, OSError):
            continue
        if 0 <= now - ts < max_age:
            seen.add(title)
            yield {
                "title": title,
                "at": ts,
                "url": item.findtext("link") or "",
                "source": item.findtext("source") or "",
            }
