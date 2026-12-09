"""Airport searches should end at a terminal, not in the middle of the airfield.

Amap's general airport point (e.g. 上海浦东国际机场) sits between the runways: a route there ended with a 4.8 km walk.
The terminals are separate points (上海浦东国际机场1号航站楼), mixed in with bus stops, car parks, taxi pools, offices,
hotels and even a housing estate called 虹桥机场新村. For a search that names an airport we keep one point per open
terminal (the one asked for first), and only fall back to the airport point when Amap lists no terminals (Daxing).
"""
import re

AIRPORT_QUERY = re.compile(r'(?:机场|airport)\s*(?:(?:T\s*\d|\d\s*号?\s*航站楼|航站楼|terminal\s*\d?)\s*)?$', re.I)
TERMINAL = re.compile(r'(\d)\s*号\s*航站楼|(?<![A-Za-z])T\s*(\d)(?!\d)|terminal\s*(\d)', re.I)  # 1号航站楼 / 白云T2航站楼 / Terminal 3
CLOSED = re.compile(r'暂停营业|停业|关闭|建设中|已停用')
NOT_FOR_PASSENGERS = re.compile(r'城市航站楼|卫星厅|公务机|货运|停车|蓄车|办公|基地|工作区|指挥部|边检|宾馆|酒店|公交站')
AIRPORT_TYPE = '150104'   # 交通设施服务;机场相关;飞机场
DEPARTURES_TYPE = '150105'  # 机场出发/到达
STATION_TYPES = ('150500', '150200')  # metro and railway stations at the airport stay, after the terminals


def is_airport_query(keyword):
    """'浦东机场', '首都机场T3', 'Pudong airport terminal 2' — but not '机场酒店' or '机场路'."""
    return bool(AIRPORT_QUERY.search((keyword or '').strip()))


def terminal_no(text):
    m = TERMINAL.search(text or '')
    return next((g for g in m.groups() if g), None) if m else None


def airport_places(keyword, pois):
    """Reorder / filter raw Amap POIs for an airport search. Returns (pois, has_terminals)."""
    if not is_airport_query(keyword):
        return pois, False
    wanted = terminal_no(keyword)
    usable = [p for p in pois if not CLOSED.search(p.get('name', '')) and not NOT_FOR_PASSENGERS.search(p.get('name', ''))]
    terminals, seen = [], set()
    for kind in (AIRPORT_TYPE, DEPARTURES_TYPE):  # the terminal itself first; its departures hall when that is all there is
        for p in usable:
            n = terminal_no(p.get('name'))
            if p.get('typecode') == kind and n and n not in seen:
                seen.add(n)
                terminals.append(p)
    terminals.sort(key=lambda p: (terminal_no(p['name']) != wanted, terminal_no(p['name'])))
    stations = [p for p in usable if p.get('typecode') in STATION_TYPES]
    if terminals:
        return terminals + stations, True
    airport = [p for p in usable if p.get('typecode') == AIRPORT_TYPE][:1]
    return (airport + stations) or [p for p in pois if not CLOSED.search(p.get('name', ''))] or pois, False
