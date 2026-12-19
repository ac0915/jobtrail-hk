"""Shared parser regressions; no network or database."""
import pytest
from datetime import date
from app.paste_parser import build_paste_preview, split_sections

@pytest.mark.parametrize('heading', ['Requirements', 'Requirements:', 'Requirements：', 'REQUIREMENTS;', 'Requirements；', '• Requirements:'])
def test_heading_variants(heading):
    assert split_sections(heading + '\nPython and C++')['requirements'] == 'Python and C++'

@pytest.mark.parametrize('marker', ['Jobs Description', 'Job Description:', 'JOBS DESCRIPTION；'])
def test_ct_header_and_footer(marker):
    text = ('Job ref no.: EX-1\nPosted on 7d ago\nNew Tab\nAuthority\nSoftware Engineer\nAuthority\n' + marker +
            '\nCompany Overview\nResponsibilities\nBuild systems.\nRequirements:\nPython and SQL.\n'
            'A three-year employment contract will be offered.\nInterested parties apply via CTgoodjobs\nSkills\nPower BI')
    result = build_paste_preview(text)
    job = result['job']
    assert job['title'] == 'Software Engineer'
    assert job['company'] == 'Authority'
    assert job['source'] == 'CTgoodjobs'
    assert job['requirements'] == 'Python and SQL.'
    assert 'Power BI' in job['description']
    assert result['raw_text'] == text

@pytest.mark.parametrize('label', ['應届畢業生', '應屆畢業生', '合約更新, 全職', 'An unfamiliar label'])
def test_indeed_optional_labels(label):
    text = ('Developer\nExample Ltd\nHong Kong\n' + label + '\n透過公司網站應徵\n職位詳情\n未提供薪酬資料\n完整職位描述\n'
            'Job description:\nWhat you will do:\nBuild systems.\nWhat you will need:\nPython.\nD&I Statement\nOther text.')
    result = build_paste_preview(text)
    assert result['can_save']
    assert result['job']['title'] == 'Developer'
    assert result['job']['salary'] is None
    assert result['job']['requirements'] == 'Python.'


def test_sales_duplicate_description_heading():
    text = ('Sales Specialist-IT Digital Signage\n[iSignage Limited](https://hk.indeed.com/cmp/example)\n•\nKwun Tong, Kowloon\n'
            '•\n月薪 $25,000 起\n[立即申請](https://smartapply.indeed.com/example)\n職位詳情\n月薪 $25,000 起\n全職\n'
            '完整職位描述\nJob description:\nSell solutions.\nRequirements:\nUniversity graduated\nFringe Benefits to successful candidate\nMedical insurance')
    job = build_paste_preview(text)['job']
    assert job['title'] == 'Sales Specialist-IT Digital Signage'
    assert job['company'] == 'iSignage Limited'
    assert job['salary'] == '月薪 $25,000 起'
    assert job['requirements'] == 'University graduated'
    assert 'Sell solutions.' in job['description']


def test_unknown_layout_retains_text():
    text = 'Unfamiliar layout\nOriginal text with C++ and C#;'
    result = build_paste_preview(text)
    assert result['result'] == 'partial'
    assert not result['can_save']
    assert result['job']['description'] == text
    assert result['raw_text'] == text
    assert result['job']['source'] is None


def test_multiple_listings_are_not_combined():
    listing = 'Developer\nExample Ltd\nJobs Description\nCompany Overview\nResponsibilities\nBuild\nRequirements\nPython'
    result = build_paste_preview(listing + '\n' + listing.replace('Developer', 'Analyst'))
    assert result['result'] == 'partial'
    assert result['job']['title'] is None
    assert result['job']['salary'] is None


def test_recommendation_salary_is_not_borrowed():
    text = ('Recommended Developer\nOther Ltd\nHong Kong\n$99,000\nNew selected company Ltd\n立即申請\n職位詳情\n'
            '未提供薪酬資料\n來源於Kowloon\n完整職位描述\nSelected job content')
    result = build_paste_preview(text)
    assert result['job']['title'] is None
    assert result['job']['salary'] is None


def test_jobsdb_paste_compatibility():
    text = 'Employer site\nDeveloper\nExample Ltd\nHong Kong\n$20,000\nResponsibilities\nBuild apps\nRequirements\nPython\nReport this job advert'
    job = build_paste_preview(text)['job']
    assert job['title'] == 'Developer'
    assert job['source'] == 'JobsDB'
    assert job['salary'] == '$20,000'


def test_length_and_blank_limits():
    with pytest.raises(ValueError):
        build_paste_preview('  ')
    with pytest.raises(ValueError):
        build_paste_preview('x' * 200001)


def test_jobsdb_full_page_copy():
    """Ctrl+A copy of a real JobsDB page: nav first, then the listing."""
    from datetime import date

    text = '\n'.join([
        'Skip to content',
        'Jobsdb',
        'English',
        'Sign in',
        'Employer site',
        'Job search',
        'People search',
        'Career advice',
        'Companies',
        'Graduates',
        'New',
        'Edvance International Holdings Limited logo',
        'AI Developer',
        'Edvance International Holdings Limited',
        'View all jobs',
        'Ngau Tau Kok, Kwun Tong District',
        'Developers/Programmers (Information & Communication Technology)',
        'Full time',
        'Sign in and add your expected salary to see matches',
        'Posted 11d ago',
        'About the role:',
        'As an AI Developer, you will embed AI into production applications.',
        'What You Will Do: Architect the System: Design the backend and API architecture.',
        'Select the AI Stack: Research foundation models and vector databases.',
        'Technical Qualifications:',
        'Python (FastAPI/Django) and JavaScript (Next.js/React).',
        'We Offer:',
        'Generous Remuneration',
        'Unlock job insights',
        'Employer questions',
        'Report this job advert',
        'Featured jobs',
        'Another Developer',
        'Other Company Limited',
        'Copyright © 1998-2026, Jobsdb',
    ])
    result = build_paste_preview(text, today=date(2026, 12, 19))
    job = result['job']
    assert result['can_save']
    assert job['title'] == 'AI Developer'
    assert job['company'] == 'Edvance International Holdings Limited'
    assert job['location'] == 'Ngau Tau Kok, Kwun Tong District'
    assert job['salary'] is None
    assert job['posted_at'] == '2026-12-08'
    assert job['source'] == 'JobsDB'
    assert 'About the role' in job['description']
    assert 'Job search' not in job['description']
    assert 'Unlock job insights' not in job['description']
    assert 'Featured jobs' not in job['description']
    assert 'Architect the System' in job['responsibilities']
    assert 'Python (FastAPI/Django)' in job['requirements']


def test_paste_keeps_source_url_from_blocked_link_import():
    text = 'Employer site\nDeveloper\nExample Ltd\nHong Kong\nResponsibilities\nBuild apps\nReport this job advert'
    job = build_paste_preview(text, source_url='https://hk.jobsdb.com/job/96338639')['job']
    assert job['url'] == 'https://hk.jobsdb.com/job/96338639'
    assert job['source'] == 'JobsDB'


def test_indeed_hk_full_page_copy():
    """Full-page copy of Indeed HK viewjob where company only appears in logo alt text."""
    from datetime import date

    text = '\n'.join([
        '主頁',
        '公司評論',
        '薪資指南',
        '履歷',
        '登入',
        'Junior Web Programmer',
        'Web Programmer 標誌',
        'Hong Kong',
        '全職',
        '直接申請',
        '保存職位',
        '職位詳情',
        '職位類型',
        '全職',
        '工作職責',
        'Develop and maintain web applications using HTML, CSS, JavaScript, and PHP.',
        'Support internal web portal enhancements.',
        '職位要求',
        'Diploma or Degree in Computer Science or related discipline.',
        'Fresh graduates are welcome.',
        '© 2026 Indeed',
    ])
    result = build_paste_preview(text, today=date(2026, 12, 19))
    job = result['job']
    assert result['can_save']
    assert job['title'] == 'Junior Web Programmer'
    assert job['company'] == 'Web Programmer'
    assert job['location'] == 'Hong Kong'
    assert job['salary'] is None
    assert job['posted_at'] is None
    assert job['source'] == 'Indeed'
    assert '主頁' not in job['description']
    assert '© 2026 Indeed' not in job['description']
    assert 'Develop and maintain web applications' in job['responsibilities']
    assert 'Diploma or Degree' in job['requirements']


def test_ctgoodjobs_full_page_copy():
    """Full-page copy of CTgoodjobs matching the real live structure."""
    from datetime import date

    text = '\n'.join([
        'Career Kit',
        'Company Profiles',
        'Learning',
        'Resources',
        'Videos',
        'Channels',
        '中文',
        'Login',
        'Register',
        'Employer Site',
        'PTgoodjobs (搵工快)',
        'WhatsApp Chatbot',
        'Finance',
        'Graduate',
        'Civil Service',
        'Human Resources',
        'IT',
        'NGO',
        'Tools',
        'AI CV Analyzer',
        'Java Programmer / Software Developer ($33K - $48K)',
        'CL Technical Services Limited',
        'Posted on 16d ago',
        'Report',
        'Print',
        'Apply Now',
        'Save Job',
        'Jobs Description',
        'Company Overview',
        'Responsibilities:',
        'Design, develop, and maintain Java enterprise applications.',
        'Collaborate with business analysts and QA teams.',
        'Requirements:',
        'Degree in Computer Science or equivalent.',
        '3+ years experience in Java and Spring Boot.',
        'Skills',
        'Java',
        'Spring Boot',
        'SQL',
        'More Information',
        'Salary',
        '38,000 - 48,000 / month',
        'Benefits',
        'Medical insurance',
        'Performance bonus',
        'Job Function',
        'Information Technology > Software Development',
        'Recommended Jobs',
        'Backend Engineer',
        'Currenxie',
        'Hong Kong > Others',
        '50,000 - 65,000 / month',
        'Posted on 2d ago',
        'Software Engineer',
        'Example Tech Limited',
        'Central',
        '40,000 - 55,000 / month',
        '© Copyright 2026 Career Times Online Limited',
    ])
    result = build_paste_preview(text, today=date(2026, 12, 19))
    job = result['job']
    assert result['can_save']
    assert job['title'] == 'Java Programmer / Software Developer ($33K - $48K)'
    assert job['company'] == 'CL Technical Services Limited'
    assert job['location'] is None
    assert '38,000 - 48,000' in (job['salary'] or '')
    assert job['posted_at'] == '2026-12-03'
    assert job['source'] == 'CTgoodjobs'
    assert 'Career Kit' not in job['description']
    assert 'Channels' not in job['description']
    assert 'AI CV Analyzer' not in job['description']
    assert 'Currenxie' not in job['description']
    assert 'Hong Kong > Others' not in job['description']
    assert 'Central' not in job['description']
    assert 'Career Times' not in job['description']
    assert 'Java enterprise applications' in job['responsibilities']
    assert 'Spring Boot' in job['requirements']
    assert 'Medical insurance' not in job['requirements']


CTGOODJOBS_NAV_LINES = [
    'Career Kit',
    'Company Profiles',
    'Learning',
    'Resources',
    'Videos',
    'Channels',
    '中文',
    'Login',
    'Register',
    'Employer Site',
    'PTgoodjobs (搵工快)',
    'WhatsApp Chatbot',
    'Finance',
    'Graduate',
    'Civil Service',
    'Human Resources',
    'IT',
    'NGO',
    'Tools',
    'AI CV Analyzer',
]

CTGOODJOBS_BODY_AND_TAIL = [
    'Responsibilities:',
    'Design, develop, and maintain Java enterprise applications.',
    'Collaborate with business analysts and QA teams.',
    'Requirements:',
    'Degree in Computer Science or equivalent.',
    '3+ years experience in Java and Spring Boot.',
    'Skills',
    'Java',
    'Spring Boot',
    'SQL',
    'More Information',
    'Salary',
    '38,000 - 48,000 / month',
    'Benefits',
    'Medical insurance',
    'Performance bonus',
    'Job Function',
    'Information Technology > Software Development',
    'Hot Courses',
    'Professional Certificate in Java Microservices',
    'HK Training Centre',
    'Recommended Jobs',
    'Senior / Backend Developer (Java Spring Boot)',
    'Currenxie',
    'Hong Kong > Others',
    'Central',
    '50,000 - 65,000 / month',
    'Posted on 2d ago',
    '© Copyright 2026 Career Times Online Limited',
]


def _assert_ctgoodjobs_listing(result):
    job = result['job']
    assert result['can_save']
    assert job['title'] == 'Java Programmer / Software Developer ($33K - $48K)'
    assert job['company'] == 'CL Technical Services Limited'
    assert job['location'] is None
    assert '38,000 - 48,000' in (job['salary'] or '')
    assert job['posted_at'] == '2026-12-03'
    assert job['source'] == 'CTgoodjobs'
    assert 'Career Kit' not in job['description']
    assert 'Channels' not in job['description']
    assert 'AI CV Analyzer' not in job['description']
    assert 'Hot Courses' not in job['description']
    assert 'Java Microservices' not in job['description']
    assert 'HK Training Centre' not in job['description']
    assert 'Currenxie' not in job['description']
    assert 'Hong Kong > Others' not in job['description']
    assert 'Central' not in job['description']
    assert 'Career Times' not in job['description']
    assert 'Java enterprise applications' in job['responsibilities']
    assert 'Spring Boot' in job['requirements']
    assert 'Medical insurance' not in job['requirements']


@pytest.mark.parametrize('header_lines', [
    pytest.param([
        'Java Programmer / Software Developer ($33K - $48K)',
        'CL Technical Services Limited',
        'Posted on 16d ago',
        'Report',
        'Print',
        'Apply Now',
        'Save Job',
        'Jobs Description',
        'Company Overview',
    ], id='reading_order'),
    pytest.param([
        'Posted on 16d ago',
        'Report',
        'Print',
        'Company Overview',
        'Java Programmer / Software Developer ($33K - $48K)',
        'Save Job',
        'CL Technical Services Limited',
        'Apply Now',
        'Jobs Description',
    ], id='posted_before_title_and_interleaved_tabs'),
    pytest.param([
        'Jobs Description',
        'Company Overview',
        'Posted on 16d ago',
        'Report',
        'Print',
        'Apply Now',
        'Save Job',
        'Java Programmer / Software Developer ($33K - $48K)',
        'CL Technical Services Limited',
    ], id='tabs_and_actions_before_title_and_company'),
    pytest.param([
        'Posted on 16d ago',
        'Java Programmer / Software Developer ($33K - $48K)',
        'Jobs Description',
        'Company Overview',
        'Report',
        'Print',
        'Save Job',
        'CL Technical Services Limited',
        'Apply Now',
    ], id='title_and_company_split_across_tabs'),
    pytest.param([
        'Posted on 16d ago',
        'Report',
        'Print',
        'Apply Now',
        'Save Job',
        'Java Programmer / Software Developer ($33K - $48K)',
        'CL Technical Services Limited',
    ], id='posted_before_title_without_description_heading'),
])
def test_ctgoodjobs_header_order_variants(header_lines):
    """CTgoodjobs capture must not depend on exact DOM extraction order of header elements."""
    from datetime import date

    text = '\n'.join(CTGOODJOBS_NAV_LINES + header_lines + CTGOODJOBS_BODY_AND_TAIL)
    result = build_paste_preview(text, today=date(2026, 12, 19))
    _assert_ctgoodjobs_listing(result)


def test_ctgoodjobs_real_page_extraction_order():
    """Live CTgoodjobs order: cookie banner, nav shortcuts including a
    'Recommended Jobs' shortcut above the header, then Posted/Report/Print
    before title/company. The nav shortcut must not end the listing region."""
    from datetime import date

    text = '\n'.join([
        'We use cookies to enhance your experience on our website. Please read and confirm your agreement to Privacy Policy and Terms and Conditions before continue to browse our website.',
        'Read and Agreed',
        'Career Kit',
        'Company Profiles',
        'Learning',
        'Resources',
        'Videos',
        'Channels',
        '中文',
        'Login',
        'Register',
        'Employer Site',
        'Recommended Jobs',
        'Top RM Jobs',
        'Part-time Jobs',
        'Finance Jobs',
        'Latest Articles',
        'Hot Articles',
        'Career Issues',
        'Channels',
        'PTgoodjobs (搵工快)',
        'WhatsApp Chatbot',
        'Finance',
        'Graduate',
        'Civil Service',
        'Human Resources',
        'IT',
        'NGO',
        'Tools',
        'Tailor CV',
        'AI CV Analyzer',
        'Mock Interview Questions',
        'AI Interview Question',
        'Posted on 16d ago',
        'Report',
        'Print',
        'Java Programmer / Software Developer ($33K - $48K)',
        'CL Technical Services Limited',
        'Apply Now',
        'Save Job',
        'Jobs Description',
        'Company Overview',
    ] + CTGOODJOBS_BODY_AND_TAIL)
    result = build_paste_preview(text, today=date(2026, 12, 19))
    _assert_ctgoodjobs_listing(result)
    assert 'cookies' not in result['job']['description']
    assert 'Top RM Jobs' not in result['job']['description']


def test_ctgoodjobs_without_description_heading():
    """CTgoodjobs full-page copy without a Job Description heading falls back to Posted on header."""
    from datetime import date

    text = '\n'.join([
        'Channels',
        'PTgoodjobs',
        'Java Programmer / Software Developer ($33K - $48K)',
        'CL Technical Services Limited',
        '38,000 - 48,000 / month',
        'Posted on 16d ago',
        'Responsibilities:',
        'Build Java backend services.',
        'Requirements:',
        'Experience with Java.',
        'Similar Jobs',
        'Backend Engineer',
        'Currenxie',
        'Hong Kong > Others',
        '50,000 - 65,000 / month',
        'Posted on 2d ago',
        '© Copyright 2026 Career Times Online Limited.',
    ])
    result = build_paste_preview(text, today=date(2026, 12, 19))
    job = result['job']
    assert result['can_save']
    assert job['title'] == 'Java Programmer / Software Developer ($33K - $48K)'
    assert job['company'] == 'CL Technical Services Limited'
    assert job['location'] is None
    assert job['salary'] == '38,000 - 48,000 / month'
    assert job['posted_at'] == '2026-12-03'
    assert job['source'] == 'CTgoodjobs'
    assert 'Currenxie' not in job['description']
    assert 'Hong Kong > Others' not in job['description']
    assert 'Build Java backend services.' in job['responsibilities']
    assert 'Experience with Java.' in job['requirements']


def test_jobsdb_chinese_mobile_paste():
    # Real phone select-all copy from Chinese JobsDB (2026-12-19):
    # header anchor is 查看所有職位, posted line is 刊登於6 小時前.
    text = '\n'.join([
        'Administrator',
        'Asian Film Awards Academy Limited',
        '查看所有職位',
        'To Kwa Wan, Kowloon City District',
        'Office Management (Administration & Office Support)',
        'Full time',
        '登入並填寫期望薪酬，以查看匹配職位',
        '刊登於6 小時前',
        'About us',
        'The Asian Film Awards Academy Limited is a prestigious organisation.',
        'About the role',
        'We are seeking a dedicated and organised Administrator.',
        'Key responsibilities',
        'Manage daily office operations.',
        "What we're looking for",
        'Proven experience in an administrative role.',
        '解鎖職位分析',
        '僱主提問',
        '舉報此招聘廣告',
    ])
    result = build_paste_preview(text, today=date(2026, 12, 19))
    job = result['job']
    assert result['can_save']
    assert job['title'] == 'Administrator'
    assert job['company'] == 'Asian Film Awards Academy Limited'
    assert job['location'] == 'To Kwa Wan, Kowloon City District'
    assert job['posted_at'] == '2026-12-19'
    assert job['source'] == 'JobsDB'
    assert '解鎖職位分析' not in job['description']


def test_jobsdb_phone_slash_flattened_copy():
    # Phone clipboard can flatten the page into one slash-separated line.
    from datetime import date

    from app.paste_parser import build_paste_preview

    text = (
        "Administrator / Asian Film Awards Academy Limited / 查看所有職位 / "
        "To Kwa Wan, Kowloon City District / Office Management / Full time / "
        "登入並填寫期望薪酬以查看薪金資訊 / 刊登於6 小時前 / About us / "
        "About the role / Manage office administration."
    )
    result = build_paste_preview(text, today=date(2026, 12, 19))
    assert result["can_save"]
    assert result["job"]["title"] == "Administrator"
    assert result["job"]["company"] == "Asian Film Awards Academy Limited"
    assert result["job"]["posted_at"] == "2026-12-19"
