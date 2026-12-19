"""Shared, conservative extraction of pasted job listings; no network or writes."""
import html
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

MAX_TEXT = 200_000
MAX_DESCRIPTION = 60_000
LINK = re.compile(r'\[([^\]\n]+)\]\(https?://[^\n]*\)')
SALARY = re.compile(
    r'(?:HK\s*\$|HKD|\$|月薪|每月)\s*\d'
    r'|\b\d{1,3}(?:,\d{3})+(?:\s*[-–—~to至]\s*\d{1,3}(?:,\d{3})+)?\s*(?:/|per)\s*(?:month|mth|year|yr)\b'
    r'|\b\d+(?:\.\d+)?k\s*[-–—~to至]\s*\d+(?:\.\d+)?k\s*(?:/|per)\s*(?:month|mth|year|yr)\b',
    re.I,
)
FULL_DESCRIPTION = {'完整職位描述', '完整职位描述', 'full job description'}
DETAILS_HEADINGS = {'職位詳情', '职位详情', 'job details'}
DESCRIPTION = FULL_DESCRIPTION | DETAILS_HEADINGS | {'job description', 'jobs description', '工作內容', '职位描述', '職位描述'}
RESP = {'responsibilities', 'key responsibilities', 'job responsibilities', 'job duties', 'duties', 'what you will do', 'what you’ll do', "what you'll do", 'what you will be doing', '工作職責', '工作內容', '職責'}
REQ = {'requirements', 'job requirements', 'qualifications', 'technical qualifications', 'what you will need', 'what you need', 'what we’re looking for', "what we're looking for", '任職要求', '職位要求', '資格'}
OTHER = {'benefits', 'fringe benefits', 'how to apply', 'nice to have', 'what we offer', 'we offer', 'about the role', 'about the job', 'unlock job insights', 'employer questions', 'featured jobs', 'company overview', '公司概覽', '福利', '待遇', '技能', 'skills', 'more information', '更多資料', 'location', 'work location', '工作地點', 'shift', 'scheduled weekly hours', 'worker type', 'employment type', 'employee type', '工種', 'd&i statement', 'education', 'experience', 'application question(s)'}
# Site chrome from a full-page (Ctrl+A) copy; never a job title or company.
NAV = {'skip to content', 'jobsdb', 'indeed', 'ctgoodjobs', 'english', 'sign in', 'sign out', 'register', 'employer site', 'job search', 'people search', 'career advice', 'companies', 'graduates', 'new', 'view all jobs', '查看所有職位', '查看所有职位', '解鎖職位分析', '僱主提問', '舉報此招聘廣告', 'featured jobs', 'unlock job insights', 'employer questions', 'explore site', '主頁', '公司評論', '薪資指南', '履歷', '登入', '保存職位', 'save', 'save job', 'report', 'print', 'channels', 'ptgoodjobs'}
APPLY = {'立即申請', '立即申请', '立即應徵', '直接申請', '透過公司網站應徵', '透過公司網站申請', '通过公司网站申请', '在公司網站申請', 'apply now', 'apply on company site', 'apply on company website', 'apply on employer site', 'apply on employer website'}
HEADER_TAGS = {'full time', 'part time', 'contract', 'permanent', 'temporary', 'freelance', 'internship', 'full-time', 'part-time', 'fresh graduate', '全職', '兼職', '合約', '永久', '臨時', '實習'}
REC_HEADINGS = {'unlock job insights', 'employer questions', 'featured jobs', 'recommended jobs', 'similar jobs', 'more jobs', 'jobs you may also like', 'jobs you might also like', 'people also viewed', 'hot courses', '熱門課程', '推薦職位', '相關職位', '類似職位', '解鎖職位分析', '僱主提問'}
CTGOODJOBS_NAV = {
    'career kit', 'company profiles', 'learning', 'resources', 'videos',
    '中文', 'login', 'whatsapp chatbot', 'ptgoodjobs (搵工快)',
    'finance', 'graduate', 'civil service', 'human resources', 'it', 'ngo',
    'tools', 'ai cv analyzer', 'new tab', 'hot courses', '熱門課程',
    'read and agreed', 'top rm jobs', 'part-time jobs', 'finance jobs',
    'latest articles', 'hot articles', 'career issues', 'tailor cv',
    'mock interview questions', 'ai interview question',
    'salary', 'pay', '月薪', '薪酬', '薪資', 'posted', 'date posted', 'posted date',
    'job function', 'job type', 'company',
}
CT_BODY_HEADINGS = DESCRIPTION | RESP | REQ | REC_HEADINGS | {
    'job highlights', 'highlights', 'about the role', 'about the job',
    'more information', '更多資料', 'skills', '技能', 'benefits', '福利',
}
MISSING_PAY = {'未提供薪酬資料', '未提供薪資', '薪酬資料未提供', 'salary not provided', 'pay not provided'}
FOOTERS = ('our office is at ', 'major stops of company coach', 'personal data collected', 'talent acquisition based on ', 'interested parties ', 'interested applicants ', 'where appropriate, applicants ', 'hkex is committed as an equal opportunity employer', 'a three-year employment contract ', 'remuneration will ', 'we offer attractive ', 'fringe benefits to ')

def visible(value):
    return LINK.sub(lambda match: match.group(1), html.unescape(value))

def key(value):
    value = unicodedata.normalize('NFKC', visible(value)).casefold()
    value = re.sub(r'^[\s•·✓✔*\-–—]+', '', value)
    return ' '.join(value.split()).rstrip(' :;：；.。')

def normalize_paste(value):
    lines = []
    for raw in (value or '').replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        line = visible(raw).strip()
        if not line:
            continue
        # Phone clipboard can flatten a page into one slash-separated
        # line: Title / Company / 查看所有職位 / Location / ...
        # Only split when it really looks like flattened page text, so
        # description lines containing " / " stay intact.
        if line.count(' / ') >= 3 and re.search(
                r'查看所有職位|查看所有职位|view all jobs', line, re.I):
            parts = [p.strip() for p in re.split(r'\s+/\s+', line) if p.strip()]
            merged = []
            for part in parts:
                # Keep salary units attached: "38,000 - 48,000 / month".
                if merged and re.fullmatch(r'(month|year|月|年)', part, re.I):
                    merged[-1] = f'{merged[-1]} / {part}'
                else:
                    merged.append(part)
            lines.extend(merged)
        else:
            lines.append(line)
    return lines

def is_salary(value):
    return bool(SALARY.search(unicodedata.normalize('NFKC', value)))

def is_location(value):
    return bool(re.search(r'hong kong|kowloon|new territories|\bdistrict\b|香港|九龍|新界|區$', value, re.I)) and not bool(re.search(r'\b(?:limited|ltd|company|solutions)\b', value, re.I))

def clean_company(value):
    """Drop the logo alt-text suffix copied from a listing page header."""
    if not value:
        return value
    return re.sub(r'(?:\s+logo|\s*標誌|\s*标志)$', '', value.strip(), flags=re.I) or value

def valid_identity(value):
    k = key(value)
    # Allow job titles with a trailing parenthesized salary range, e.g. "Developer ($33K - $48K)".
    stripped = re.sub(r'\s*\([^()]*\)\s*$', '', value).strip()
    salary_only = is_salary(value) and (not stripped or is_salary(stripped))
    return (bool(k) and len(value) <= 200 and not salary_only
            and not re.fullmatch(r'\d(?:\.\d)?(?: out of 5(?: stars)?)?', k)
            and k not in DESCRIPTION | RESP | REQ | OTHER | APPLY | NAV
            and not k.startswith(('http://', 'https://', 'job ref', 'posted on', 'posted ')))

def split_sections(description):
    parts = {'responsibilities': [], 'requirements': []}
    current = None
    for line in (description or '').splitlines():
        k = key(line)
        label = k.split(':', 1)[0].strip()
        # Heading and content on one line, e.g. "What You Will Do: Architect …".
        inline = line.split(':', 1)[1].strip() if ':' in line and label in RESP | REQ else None
        if k in RESP or label in RESP:
            current = 'responsibilities'
            if inline:
                parts[current].append(inline)
        elif k in REQ or label in REQ:
            current = 'requirements'
            if inline:
                parts[current].append(inline)
        elif (k in OTHER or label in OTHER or k.startswith(FOOTERS)
              or k.startswith(('job types:', 'pay:'))):
            current = None
        elif k in DESCRIPTION:
            continue
        elif current:
            parts[current].append(line)
    return {name: '\n'.join(lines).strip()[:20000] or None for name, lines in parts.items()}

def source_hint(text, source_url=None):
    signals = set()
    for url in re.findall(r'https?://[^\s\)"<>]+', text) + ([source_url] if source_url else []):
        host = (urlparse(url).hostname or '').casefold()
        for domain, name in [('indeed.com', 'Indeed'), ('ctgoodjobs.hk', 'CTgoodjobs'), ('jobsdb.com', 'JobsDB')]:
            if host == domain or host.endswith('.' + domain):
                signals.add(name)
    if re.search(r'(?:©|copyright)\s*(?:©|copyright)?\s*(?:\d{4}(?:\s*[-–]\s*\d{4})?\s*,?\s*)?indeed\b', text, re.I):
        signals.add('Indeed')
    if (re.search(r'\bvia\s+ctgoodjobs\b', text, re.I)
            or re.search(r'(?:©|copyright)\s*(?:©|copyright)?\s*(?:\d{4}(?:\s*[-–]\s*\d{4})?\s*,?\s*)?(?:career times(?: online limited)?|ctgoodjobs)\b', text, re.I)):
        signals.add('CTgoodjobs')
    return next(iter(signals)) if len(signals) == 1 else None

def parse_posted_line(line, today):
    k = key(line)
    match = re.fullmatch(r'posted(?: on)? (\d+)\s*d\+? ago', k) or re.fullmatch(r'posted(?: on)? (\d+) days? ago', k)
    if match:
        return (today - timedelta(days=int(match.group(1)))).isoformat()
    if k in {'posted today', 'posted just now'}:
        return today.isoformat()
    if k == 'posted yesterday':
        return (today - timedelta(days=1)).isoformat()
    match = re.fullmatch(r'posted(?: on)? (\d+)\s*(?:h|hours?|mins?|minutes?) ago', k)
    if match:
        return today.isoformat()
    # Chinese JobsDB mobile header, e.g. 刊登於6 小時前 / 刊登於3天前.
    match = re.fullmatch(r'刊登[於于]\s*(\d+)\s*(分鐘|分钟|小時|小时|天|日)前', k)
    if match:
        days = int(match.group(1)) if match.group(2) in {'天', '日'} else 0
        return (today - timedelta(days=days)).isoformat()
    if k in {'刊登於今天', '刊登于今天', '刊登於今日', '刊登于今日', '刊登於剛剛', '刊登于刚刚'}:
        return today.isoformat()
    if k in {'刊登於昨天', '刊登于昨天'}:
        return (today - timedelta(days=1)).isoformat()
    return None

def parse_posted(lines, today):
    """Relative posted date from listing header lines, e.g. 'Posted 11d ago'."""
    for line in lines:
        parsed = parse_posted_line(line, today)
        if parsed is not None:
            return parsed
    return None

def _ct_is_noise(name, k, today):
    return (
        not valid_identity(name)
        or parse_posted_line(name, today) is not None
        or k in CTGOODJOBS_NAV | HEADER_TAGS | REC_HEADINGS
        or k.startswith(('ptgoodjobs', 'job ref', 'we use cookies'))
        or bool(re.fullmatch(r'[\d.,]+(?:\s*[-–—~to至]\s*[\d.,]+)?', k))
    )

def _ct_looks_like_prose(name):
    stripped = name.strip()
    if re.search(r'[.。]$', stripped) and not re.search(r'\b(?:ltd|inc|corp|co|llc)\.$', stripped, re.I):
        return True
    return len(stripped.split()) > 14

def _pick_ct_pair(cands, keys, from_end=True):
    if not cands:
        return None, None
    if from_end:
        company_idx = cands[-1]
        title_idx = next((idx for idx in reversed(cands[:-1]) if keys[idx] != keys[company_idx]), None)
        return title_idx, company_idx
    title_idx = cands[0]
    company_idx = next((idx for idx in cands[1:] if keys[idx] != keys[title_idx]), None)
    return title_idx, company_idx

def _resolve_ct_header(lower, desc_idx, anchor_end, names, keys, today):
    """Find (title, company, metadata, anchor_start) in a CTgoodjobs header regardless of line order."""
    before_cands = [j for j in range(lower, desc_idx) if not _ct_is_noise(names[j], keys[j], today)]
    title_idx, company_idx = _pick_ct_pair(before_cands, keys, from_end=True)
    header_end = desc_idx
    anchor_start = desc_idx
    if title_idx is None or company_idx is None:
        after_limit = next(
            (j for j in range(desc_idx + 1, min(anchor_end, desc_idx + 25))
             if keys[j] in CT_BODY_HEADINGS or keys[j].split(':', 1)[0].strip() in CT_BODY_HEADINGS),
            min(anchor_end, desc_idx + 25),
        )
        after_cands = [
            j for j in range(desc_idx + 1, after_limit)
            if not _ct_is_noise(names[j], keys[j], today) and not _ct_looks_like_prose(names[j])
        ]
        if len({keys[j] for j in after_cands}) >= 2:
            title_idx, company_idx = _pick_ct_pair(after_cands, keys, from_end=False)
            header_end = after_limit
            anchor_start = max(desc_idx, company_idx)
        elif before_cands and after_cands:
            t_idx, c_idx = _pick_ct_pair([before_cands[-1]] + after_cands, keys, from_end=False)
            if t_idx is not None and c_idx is not None:
                title_idx, company_idx = t_idx, c_idx
                header_end = after_limit
                anchor_start = max(desc_idx, company_idx)
    if title_idx is None or company_idx is None:
        return None, None, names[lower:desc_idx], desc_idx
    metadata = [names[j] for j in range(lower, header_end) if j not in (title_idx, company_idx)]
    return names[title_idx], clean_company(names[company_idx]), metadata, anchor_start

def build_paste_preview(text, source_url=None, today=None):
    if today is None:
        today = datetime.now(timezone(timedelta(hours=8))).date()
    if not text.strip():
        raise ValueError('Please paste some job text.')
    if len(text) > MAX_TEXT:
        raise ValueError('Pasted text exceeded the size limit.')
    records = [(line, visible(line).strip(), key(line)) for line in normalize_paste(text) if key(line)]
    names = [row[1] for row in records]
    keys = [row[2] for row in records]
    hint = source_hint(text, source_url)
    # A recommendation label can also be a navigation shortcut above the
    # listing (CTgoodjobs shows "Recommended Jobs" in its top shortcuts), so
    # only a recommendation/footer line after the description heading ends
    # the listing region; an earlier one must not cut the header off.
    first_desc = next((i for i, k in enumerate(keys)
                       if k in DESCRIPTION | RESP | REQ
                       or k.split(':', 1)[0].strip() in RESP | REQ), None)
    anchor_floor = first_desc + 1 if first_desc is not None else 0
    anchor_end = next((i for i in range(anchor_floor, len(keys))
                       if keys[i] in REC_HEADINGS or keys[i].startswith(('©', 'copyright ©'))), len(keys))
    anchors = []
    for i, k in enumerate(keys[:anchor_end]):
        if k not in DESCRIPTION:
            continue
        if i and keys[i - 1] in DESCRIPTION:
            continue
        if k in DETAILS_HEADINGS:
            # Prefer a nearby full-description heading so metadata after 職位詳情 is preserved.
            ahead = next((j for j in range(i + 1, min(anchor_end, i + 15))
                          if keys[j] in FULL_DESCRIPTION or keys[j] in APPLY), None)
            if ahead is not None and keys[ahead] in FULL_DESCRIPTION:
                continue
        # A heading within an existing body is not a new listing without a new header.
        lower = max(anchors[-1]['start'] if anchors else 0, i - 60)
        apply = next((j for j in range(i - 1, lower - 1, -1) if keys[j] in APPLY), None)
        overview = i + 1 < len(keys) and keys[i + 1] == 'company overview'
        title = company = location = None
        metadata = []
        kind = None
        anchor_start = i
        if overview or k == '工作內容' or (hint == 'CTgoodjobs' and k in DESCRIPTION):
            kind = 'CTgoodjobs'
            if hint == 'CTgoodjobs':
                title, company, metadata, anchor_start = _resolve_ct_header(
                    lower, i, anchor_end, names, keys, today
                )
            else:
                stop = apply if apply is not None and apply >= i - 5 else i
                if stop >= 2 and all(valid_identity(s) for s in names[stop - 2:stop]):
                    title, company = names[stop - 2:stop]
                    metadata = names[stop:i]
                else:
                    cursor = stop - 1
                    while cursor >= lower and (
                        is_salary(names[cursor])
                        or parse_posted_line(names[cursor], today) is not None
                        or keys[cursor] in APPLY | NAV | HEADER_TAGS
                        or keys[cursor].startswith('job ref')
                    ):
                        cursor -= 1
                    metadata = names[cursor + 1:i]
                    if cursor >= 1:
                        pair = (names[cursor - 1], names[cursor])
                        if all(valid_identity(s) for s in pair) and pair[0] != pair[1]:
                            title, company = pair
        elif apply is not None:
            kind = 'Indeed'
            # Choose identity next to the selected listing, never metadata from recommendations.
            context = [j for j in range(max(lower, apply - 30), apply)
                       if not re.fullmatch(r'\d(?:\.\d)?(?: out of 5(?: stars)?)?', keys[j])]
            loc_pos = next((p for p in range(len(context) - 1, -1, -1)
                            if is_location(names[context[p]]) and not is_salary(names[context[p]])), None)
            if loc_pos is not None:
                loc = context[loc_pos]
                location = names[loc]
                if loc_pos >= 2:
                    pair = [names[context[loc_pos - 2]], names[context[loc_pos - 1]]]
                    if all(valid_identity(s) and not is_location(s) for s in pair):
                        title, company = pair
                tail = names[loc + 1:apply]
                if any(re.search(r'\b(?:limited|ltd|gmbh|corporation)\b', s, re.I) for s in tail):
                    title = company = None
                metadata = names[apply + 1:i]
                if title and company:
                    metadata = names[loc + 1:apply] + metadata
                origin = next((s[3:].strip() for s in names[apply + 1:i] if s.startswith('來源於')), None)
                if origin and key(origin) != key(location):
                    title = company = None
                    location = origin[:200]
                    metadata = names[apply + 1:i]
                # Unknown labels are tolerated, but suspicious multi-card tails trigger manual review.
                if sum(is_location(s) for s in names[loc + 1:apply]) > 0:
                    title = company = None
            else:
                metadata = names[apply + 1:i]
        else:
            continue
        if anchors and apply is None and not overview and k != '工作內容':
            continue
        anchors.append({'start': anchor_start, 'title': title, 'company': company, 'location': location,
                        'metadata': metadata, 'kind': kind})
    if not anchors and hint == 'CTgoodjobs':
        # CTgoodjobs header without a description heading: tolerate posted/actions in any order before body.
        body_start = next(
            (i for i in range(anchor_end)
             if keys[i] in DESCRIPTION | RESP | REQ | {'job highlights', 'highlights', 'about the role', 'about the job'}
             or keys[i].split(':', 1)[0].strip() in RESP | REQ | {'about the role', 'about the job', 'job highlights'}),
            None,
        )
        if body_start is not None and any(
            parse_posted_line(names[j], today) is not None or keys[j] in APPLY | {'report', 'print', 'save job'}
            for j in range(body_start)
        ):
            cands = [j for j in range(body_start) if not _ct_is_noise(names[j], keys[j], today)]
            title_idx, company_idx = _pick_ct_pair(cands, keys, from_end=True)
            if title_idx is not None and company_idx is not None:
                metadata = [names[j] for j in range(body_start) if j not in (title_idx, company_idx)]
                anchors.append(dict(start=body_start - 1, title=names[title_idx],
                                    company=clean_company(names[company_idx]),
                                    location=None, metadata=metadata, kind='CTgoodjobs'))
        if not anchors:
            for pos in range(anchor_end):
                if parse_posted_line(names[pos], today) is None:
                    continue
                cands = [j for j in range(pos) if not _ct_is_noise(names[j], keys[j], today)]
                title_idx, company_idx = _pick_ct_pair(cands, keys, from_end=True)
                if title_idx is None or company_idx is None:
                    continue
                fallback_end = next(
                    (i for i in range(pos + 1, min(anchor_end, pos + 15))
                     if keys[i] in DESCRIPTION | RESP | REQ | {'job highlights', 'highlights', 'about the role', 'about the job'}
                     or keys[i].split(':', 1)[0].strip() in RESP | REQ | {'about the role', 'about the job', 'job highlights'}),
                    pos + 1,
                )
                metadata = [names[j] for j in range(fallback_end) if j not in (title_idx, company_idx)]
                anchors.append(dict(start=fallback_end - 1, title=names[title_idx],
                                    company=clean_company(names[company_idx]),
                                    location=None, metadata=metadata, kind='CTgoodjobs'))
                break
    if not anchors:
        # JobsDB listing header: title / company / "View all jobs" / location.
        # Anchoring here avoids the site navigation a full-page copy starts with.
        for pos, k in enumerate(keys):
            if k not in {'view all jobs', '查看所有職位', '查看所有职位'} or pos < 2:
                continue
            title, company = names[pos - 2], clean_company(names[pos - 1])
            if not (valid_identity(title) and valid_identity(company)) or title == company:
                continue
            body_start = next((i for i in range(pos + 1, len(keys))
                               if keys[i] in RESP | REQ | DESCRIPTION
                               or keys[i].split(':', 1)[0].strip() in RESP | REQ | {'about the role', 'about the job', 'about us', '關於我們'}), None)
            if body_start is None:
                continue
            metadata = names[pos + 1:body_start]
            location = next((s for s in metadata if is_location(s) and not is_salary(s)), None)
            anchors.append(dict(start=body_start - 1, title=title, company=company,
                                location=location, metadata=metadata, kind='JobsDB'))
            break
    if not anchors and any(k.startswith('report this job') for k in keys):
        # Legacy JobsDB paste shape: "Employer site" directly above the listing.
        # Skip navigation occurrences, whose next lines are menu items.
        for pos, k in enumerate(keys):
            if k != 'employer site':
                continue
            pair = names[pos + 1:pos + 3]
            if len(pair) != 2 or not all(valid_identity(s) for s in pair):
                continue
            body_start = next((i for i in range(pos + 3, len(keys)) if keys[i] in RESP | REQ), None)
            if body_start is None:
                continue
            metadata = names[pos + 3:body_start]
            location = next((s for s in metadata if is_location(s) and not is_salary(s)), None)
            anchors.append(dict(start=body_start - 1, title=pair[0], company=clean_company(pair[1]),
                                location=location, metadata=metadata, kind='JobsDB'))
            break
    warnings = ['請核對辨識結果；儲存前可修改資料。 / Review and edit the extracted details before saving.']
    ambiguous = len(anchors) > 1
    chosen = anchors[0] if anchors and not ambiguous else None
    title = chosen['title'] if chosen else None
    company = clean_company(chosen['company']) if chosen else None
    if title == company:
        title = None
    location = chosen['location'] if chosen else None
    kind = chosen['kind'] if chosen else None
    source = hint or kind
    if hint and kind and hint != kind:
        source = None
        warnings.append('來源線索不一致，請確認。 / Conflicting source hints; please check.')
    start = chosen['start'] + 1 if chosen else 0
    skip_leading = DESCRIPTION | {'company overview'}
    if kind == 'CTgoodjobs':
        skip_leading = skip_leading | APPLY | {'report', 'print', 'save', 'save job'}
    while start < len(keys) and keys[start] in skip_leading:
        start += 1
    end = len(records)
    if chosen:
        end = next((i for i in range(start, len(keys))
                    if keys[i] in REC_HEADINGS
                    or keys[i].startswith(('©', 'copyright ©', '舉報職位', '举报职位', 'report job', 'report this job', '職場攻略'))), end)
    description = '\n'.join(row[0] for row in records[start:end]) if chosen else text
    metadata = chosen['metadata'] if chosen else []
    salary = None
    if chosen and not any(key(s) in MISSING_PAY for s in metadata):
        pay_lines = [s for s in metadata if is_salary(s)]
        if not pay_lines:
            for idx in range(start, end):
                if re.match(r'^(?:pay|salary|月薪|薪酬|薪資)\s*[:：]?', names[idx], re.I) and is_salary(names[idx]):
                    pay_lines.append(names[idx])
                elif keys[idx] in {'pay', 'salary', '月薪', '薪酬', '薪資'} and idx + 1 < end and is_salary(names[idx + 1]):
                    pay_lines.append(names[idx + 1])
        if len(set(pay_lines)) == 1:
            salary = pay_lines[0][:200]
        elif len(set(pay_lines)) > 1:
            warnings.append('找到多個薪資值，請確認。 / Multiple salary values; please check.')
    if chosen and not location:
        for i in range(chosen['start'] + 1, start):
            if keys[i].startswith('來源於'):
                location = names[i][3:].strip()[:200] or None
        for i in range(start, end):
            if keys[i] in {'工作地點', 'location', 'work location'} and i + 1 < end:
                if is_location(names[i + 1]):
                    location = names[i + 1][:200]
                break
    if ambiguous:
        source = hint
        warnings.append('可能含多份職位；已保留原文，請只保留一份或手動填寫。 / Multiple listings detected; select one or fill in details manually.')
    if not chosen or not title or not company:
        warnings.append('已保留文字，請補填職位及公司。 / Text retained; please complete the title and company.')
    if len(description) > MAX_DESCRIPTION:
        warnings.append('描述超過儲存上限，只保留前 60,000 字元；完整貼文在 raw_text。 / Description truncated to 60,000 characters; full paste is in raw_text.')
    sections = split_sections(description) if chosen else {'responsibilities': None, 'requirements': None}
    posted_at = parse_posted(names[:end], today) if chosen else None
    url = source_url
    if not url:
        match = re.search(r'https?://[^\s\)"<>]+', text)
        if match and source_hint(match.group(0)):
            url = match.group(0).rstrip('.,;')
    job = dict(title=title, company=company, url=url, location=location, salary=salary,
               source=source, status='saved', notes=None, applied_at=None, posted_at=posted_at,
               apply_by=None, description=description[:MAX_DESCRIPTION], cover_letter=None, **sections)
    missing = [name for name in ('title', 'company') if not job[name]]
    return dict(result='partial' if missing else 'ready', job=job, source_job_id=None,
                extraction_method='paste_text', missing_required=missing,
                missing_optional=[name for name in ('location', 'salary') if not job[name]],
                can_save=not missing, warnings=warnings, saved=False, raw_text=text)
