import math
import random
import time
import heapq
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple, Optional

try:
    from PIL import Image, ImageTk, ImageEnhance
except ImportError:
    raise SystemExit('Pillow is required. Install with: pip install pillow')

ROOT = Path(__file__).resolve().parent
MAP_PATH = ROOT / 'assets' / 'city_map.png'

# -----------------------------
# Simulation constants
# -----------------------------
REAL_TICK_MS = 50
SIM_SECONDS_PER_TICK = 60.0  # 1 simulated minute every 50 ms
HOME_DEPARTURE_SECONDS = 2.0
MAX_TRAFFIC_CARS = 500
MAP_W, MAP_H = 2048, 1365

# -----------------------------
# Data models
# -----------------------------
@dataclass
class Node:
    id: str
    x: float
    y: float
    kind: str = 'junction'
    region: str = ''

@dataclass
class Edge:
    a: str
    b: str
    length_m: float
    road_type: str
    speed_kmh: float
    capacity_vph: float
    signal: Optional[str] = None

@dataclass
class Signal:
    node: str
    ns_green: int = 30
    ew_green: int = 30
    yellow: int = 4
    offset: int = 0
    ns_state: str = 'GREEN'

    @property
    def cycle(self):
        return self.ns_green + self.ew_green + self.yellow * 2

    def state_at(self, world_seconds: int) -> str:
        t = (world_seconds + self.offset) % self.cycle
        if t < self.ns_green:
            return 'NS_GREEN'
        if t < self.ns_green + self.yellow:
            return 'NS_YELLOW'
        if t < self.ns_green + self.yellow + self.ew_green:
            return 'EW_GREEN'
        return 'EW_YELLOW'

@dataclass
class Building:
    id: str
    name: str
    kind: str
    node: str
    capacity: int = 100

@dataclass
class Home:
    id: str
    block_id: str
    x: float
    y: float
    access_node: str
    students: bool
    workers: bool
    chain_trip: bool
    leisure_affinity: float

@dataclass
class Car:
    id: int
    home_id: str
    current_node: str
    destination: str
    route: List[str]
    route_mode: str
    edge_index: int = 0
    progress_m: float = 0.0
    active: bool = False
    color: str = '#f2f2f2'
    speed_factor: float = 1.0
    wait_seconds: float = 0.0
    distance_m: float = 0.0
    travel_seconds: float = 0.0
    stops: int = 0
    vehicle_class: str = 'normal'
    source: str = 'household'
    home_phase: bool = False
    home_progress: float = 0.0
    parked_at: str = 'home'
    trip_queue: List[str] = field(default_factory=list)

    def reset_metrics(self):
        self.wait_seconds = 0
        self.distance_m = 0
        self.travel_seconds = 0
        self.stops = 0

# -----------------------------
# City model
# -----------------------------
class CityModel:
    def __init__(self):
        self.nodes: Dict[str, Node] = {}
        self.edges: List[Edge] = []
        self.adj: Dict[str, List[Tuple[str, Edge]]] = {}
        self.signals: Dict[str, Signal] = {}
        self.buildings: Dict[str, Building] = {}
        self.homes: List[Home] = []
        self.node_buildings: Dict[str, List[str]] = {}
        self._build_map()

    def _node(self, nid, x, y, kind='junction', region=''):
        self.nodes[nid] = Node(nid, x, y, kind, region)
        self.adj.setdefault(nid, [])

    def _edge(self, a, b, road_type, speed, capacity, signal=None):
        na, nb = self.nodes[a], self.nodes[b]
        length = math.hypot(na.x - nb.x, na.y - nb.y)
        e = Edge(a, b, length, road_type, speed, capacity, signal)
        self.edges.append(e)
        self.adj[a].append((b, e))
        self.adj[b].append((a, Edge(b, a, length, road_type, speed, capacity, signal)))

    def _building(self, bid, name, kind, node, capacity=100):
        self.buildings[bid] = Building(bid, name, kind, node, capacity)
        self.node_buildings.setdefault(node, []).append(bid)

    def _nearest_node(self, x, y):
        return min(self.nodes.values(), key=lambda n: math.hypot(n.x-x, n.y-y)).id

    def _add_home_block(self, block_id, x, y, access_node=None, rows=5):
        access = access_node or self._nearest_node(x, y)
        offsets = [(-30, -10), (-15, 12), (0, -10), (15, 12), (30, -10)]
        # Fixed household profiles make the simulation reproducible but still varied.
        for i, (dx, dy) in enumerate(offsets, 1):
            idx = len(self.homes)
            student = (idx % 5) in (0, 1, 2)
            worker = (idx % 7) not in (0, 4)
            chain = student and worker and (idx % 4 == 0)
            affinity = 0.45 + ((idx * 17) % 55) / 100.0
            self.homes.append(Home(f'{block_id}-H{i}', block_id, x+dx, y+dy, access, student, worker, chain, affinity))

    def _build_map(self):
        coords = {
            'NW': (600, 180), 'N': (1020, 180), 'NE': (1435, 180),
            'W1': (470, 430), 'C1': (760, 430), 'C2': (1020, 430), 'E1': (1280, 430), 'E2': (1580, 430),
            'W2': (470, 680), 'C3': (760, 680), 'CP': (1020, 680), 'C4': (1280, 680), 'E3': (1580, 680),
            'W3': (470, 930), 'C5': (760, 930), 'C6': (1020, 930), 'E4': (1280, 930), 'E5': (1580, 930),
            'SW': (600, 1180), 'S': (1020, 1180), 'SE': (1435, 1180),
            'LNW': (250, 250), 'LNE': (1790, 250), 'LSW': (250, 1100), 'LSE': (1790, 1100),
        }
        for nid, (x, y) in coords.items():
            self._node(nid, x, y)

        for a, b in [('NW','N'),('N','NE'),('W2','CP'),('CP','E3'),('SW','S'),('S','SE'),
                     ('NW','W1'),('W1','W2'),('W2','W3'),('W3','SW'),('N','C2'),('C2','CP'),('CP','C6'),('C6','S'),
                     ('NE','E1'),('E1','E3'),('E3','E4'),('E4','SE')]:
            self._edge(a, b, 'main', 55, 1800)

        secondary = [
            ('W1','C1'),('C1','C2'),('C2','E1'),('E1','E2'),
            ('W2','C3'),('C3','C2'),('C2','C4'),('C4','E3'),
            ('W3','C5'),('C5','C6'),('C6','E4'),('E4','E5'),
            ('C1','C3'),('C3','C5'),('C4','C6'),('C6','SE'),('C2','S')
        ]
        for a,b in secondary:
            self._edge(a,b,'secondary',40,1000)

        locals_ = [
            ('LNW','W1'),('LNW','NW'),('LNE','NE'),('LNE','E2'),
            ('LSW','W3'),('LSW','SW'),('LSE','SE'),('LSE','E5'),
            ('W1','W2'),('E2','E3'),('W3','W2'),('E4','E3'),
            ('C1','NW'),('E1','NE'),('C5','SW'),('E5','SE'),
            ('C3','W2'),('C4','E3'),('C5','W3'),('C6','E4')
        ]
        for a,b in locals_:
            key = {a,b}
            if not any({e.a,e.b} == key for e in self.edges):
                self._edge(a,b,'local',30,500)

        # Independent fixed-time traffic lights: the optimizer does NOT modify these.
        self.signals = {
            'W2': Signal('W2', 28, 36, 4, 3),
            'C2': Signal('C2', 35, 35, 4, 0),
            'CP': Signal('CP', 40, 30, 4, 7),
            'E3': Signal('E3', 30, 42, 4, 11),
            'C6': Signal('C6', 34, 32, 4, 16),
            'S': Signal('S', 30, 40, 4, 22),
        }
        for e in self.edges:
            if e.a in self.signals:
                e.signal = e.a
            elif e.b in self.signals:
                e.signal = e.b

        for bid, name, node in [('S01','North School','C1'),('S02','South School','C5'),('S03','East School','E3')]:
            self._building(bid,name,'school',node,700)
        for bid, name, node in [('H01','Central Hospital','C4'),('H02','West Hospital','W2')]:
            self._building(bid,name,'hospital',node,1000)
        for bid, name, node in [('O01','Central Office','C2'),('O02','East Office','E1'),('O03','South Office','C6'),('O04','North Office','N')]:
            self._building(bid,name,'office',node,1500)

        leisure = [
            ('L01','Central City Park','leisure','CP',2500),
            ('L02','North District Park','leisure','NW',800),
            ('L03','South District Park','leisure','SW',800),
            ('L04','Mall','leisure','E2',1800),
            ('L05','Museum','leisure','W1',700),
            ('L06','Restaurant District','leisure','E4',1200),
            ('L07','Lake / Dam','leisure','SE',1200),
            ('L08','Cinema','leisure','W3',900),
        ]
        for row in leisure:
            self._building(*row)

        # 24 residential blocks × 5 households = 120 persistent household vehicles.
        blocks = [
            ('B01',150,190),('B02',300,190),('B03',150,330),('B04',300,330),('B05',150,470),('B06',300,470),
            ('B07',1740,190),('B08',1890,190),('B09',1740,330),('B10',1890,330),('B11',1740,470),('B12',1890,470),
            ('B13',150,850),('B14',300,850),('B15',150,990),('B16',300,990),('B17',150,1130),('B18',300,1130),
            ('B19',1740,850),('B20',1890,850),('B21',1740,990),('B22',1890,990),('B23',1740,1130),('B24',1890,1130),
        ]
        for bid,x,y in blocks:
            access = self._nearest_node(x,y)
            self._add_home_block(bid,x,y,access)

    def neighbors(self, node):
        return self.adj[node]

# -----------------------------
# Context-driven demand generator
# -----------------------------
class ConstraintDrivenTraffic:
    """Creates a persistent one-car-per-household synthetic fleet.
    Household trips are determined by time, weekday, weather and constraints.
    """
    def __init__(self, city: CityModel, seed: int = 26137):
        self.city = city
        self.rng = random.Random(seed)
        self.day_name = 'Monday'
        self.schools = [b for b in city.buildings.values() if b.kind == 'school']
        self.offices = [b for b in city.buildings.values() if b.kind == 'office']
        self.hospitals = [b for b in city.buildings.values() if b.kind == 'hospital']
        self.leisure = [b for b in city.buildings.values() if b.kind == 'leisure']

    def set_context(self, day_name: str):
        self.day_name = day_name

    def is_workday(self):
        return self.day_name not in ('Saturday', 'Sunday')

    def choose_destination(self, kind: str, origin_node: str, weather: str):
        candidates = {'school': self.schools, 'office': self.offices, 'hospital': self.hospitals, 'leisure': self.leisure}[kind]
        weights = []
        o = self.city.nodes[origin_node]
        for b in candidates:
            d = math.hypot(o.x-self.city.nodes[b.node].x, o.y-self.city.nodes[b.node].y)
            w = 1.0 / (0.20 + d/1000.0)
            if kind == 'leisure':
                if weather == 'Rain' and b.id in ('L04','L05','L06'): w *= 1.6
                if weather == 'Summer' and b.id in ('L04','L07','L01'): w *= 1.45
                if weather == 'Winter' and b.id in ('L03','L07','L08'): w *= 1.25
            weights.append(w)
        return self.rng.choices(candidates, weights=weights, k=1)[0]

    def desired_trip(self, home: Home, sim_seconds: int, weather: str, current_node: str, parked_at: str):
        hour = (sim_seconds % 86400) / 3600.0
        workday = self.is_workday()

        # Predictable school wave.
        if workday and home.students and 5.75 <= hour < 7.30:
            if parked_at == 'home' or current_node == home.access_node:
                school = self.choose_destination('school', home.access_node, weather)
                return [school.node]

        # Student -> office chain. A household marked as chain_trip goes school -> office.
        if workday and home.chain_trip and home.workers and 7.20 <= hour < 9.30:
            office = self.choose_destination('office', current_node, weather)
            if current_node != office.node:
                return [office.node]

        # Main office arrival wave.
        if workday and home.workers and 7.45 <= hour < 9.30:
            if parked_at == 'home' or current_node == home.access_node:
                office = self.choose_destination('office', home.access_node, weather)
                return [office.node]

        # School return wave.
        if workday and home.students and 13.75 <= hour < 15.30:
            if current_node != home.access_node:
                return [home.access_node]

        # Office return wave.
        if workday and home.workers and 16.75 <= hour < 19.45:
            if current_node != home.access_node:
                return [home.access_node]

        # Leisure demand in afternoons/evenings and on weekends.
        if (workday and 16.30 <= hour < 21.30) or ((not workday) and 7.30 <= hour < 21.30):
            base = 0.42 if workday else 0.78
            if weather == 'Rain': base *= 0.82
            elif weather == 'Summer': base *= 1.08
            elif weather == 'Winter': base *= 1.04
            if home.leisure_affinity < base and parked_at == 'home':
                leisure = self.choose_destination('leisure', home.access_node, weather)
                return [leisure.node, home.access_node] if self.rng.random() < 0.65 else [leisure.node]

        return []

# -----------------------------
# Routing / prediction engine
# -----------------------------
class RoutingEngine:
    def __init__(self, city: CityModel):
        self.city = city

    def congestion_ratio(self, edge: Edge, traffic_counts: Dict[Tuple[str,str], int]):
        key = (min(edge.a,edge.b), max(edge.a,edge.b))
        return traffic_counts.get(key, 0) / max(edge.capacity_vph, 1)

    def signal_delay(self, edge: Edge, world_seconds: int, from_node: str):
        sid = edge.signal
        if not sid or sid not in self.city.signals:
            return 0.0
        sig = self.city.signals[sid]
        state = sig.state_at(world_seconds)
        n1, n2 = self.city.nodes[from_node], self.city.nodes[sid]
        dx, dy = n2.x - n1.x, n2.y - n1.y
        north_south = abs(dy) >= abs(dx)
        allowed = state == 'NS_GREEN' if north_south else state == 'EW_GREEN'
        if allowed:
            return 0.0
        t = (world_seconds + sig.offset) % sig.cycle
        if north_south:
            return max(0.0, min(sig.cycle - t, sig.cycle))
        return max(0.0, min((sig.ns_green + sig.yellow + sig.ew_green + sig.yellow - t) % sig.cycle, sig.cycle))

    def edge_cost(self, edge: Edge, counts, world_seconds: int, optimized=True):
        base = edge.length_m / (edge.speed_kmh * 1000 / 3600)
        light = self.signal_delay(edge, world_seconds, edge.a)
        if not optimized:
            return base + light
        r = self.congestion_ratio(edge, counts)
        penalty_factor = 1.0 + 2.2 * (r ** 2) + 4.0 * max(0.0, r - 0.70) ** 3
        return base * penalty_factor + light

    def shortest_path(self, start, goal, counts, world_seconds, optimized):
        pq = [(0.0, start)]
        dist = {start: 0.0}
        prev = {}
        while pq:
            d,u = heapq.heappop(pq)
            if d != dist.get(u):
                continue
            if u == goal:
                break
            for v, edge in self.city.neighbors(u):
                nd = d + self.edge_cost(edge, counts, world_seconds, optimized)
                if nd < dist.get(v, float('inf')):
                    dist[v] = nd
                    prev[v] = u
                    heapq.heappush(pq,(nd,v))
        if goal not in dist:
            return []
        path = [goal]
        cur = goal
        while cur != start:
            cur = prev[cur]
            path.append(cur)
        return list(reversed(path))

# -----------------------------
# Main application
# -----------------------------
class TrafficApp:
    def __init__(self, root):
        self.root = root
        root.title('SIH26137 — Constraint-Driven Algorithmic Traffic Prediction | Prototype v0.3')
        root.geometry('1500x930')
        root.minsize(1200,760)

        self.city = CityModel()
        self.generator = ConstraintDrivenTraffic(self.city)
        self.router = RoutingEngine(self.city)
        self.generator.set_context('Monday')

        self.running = False
        self.world_seconds = 7 * 3600 + 50 * 60
        self.day_index = 0
        self.days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
        self.weather = 'Clear'
        self.cars: List[Car] = []
        self.next_car_id = 1
        self.traffic_counts: Dict[Tuple[str,str], int] = {}
        self.test_car: Optional[Car] = None
        self.test_running = False
        self.test_mode = 'normal'
        self.test_start = 'LNW'
        self.test_goal = 'L04'
        self.generated_trips = 0
        self.last_demand_refresh = -999999
        self.predicted_counts: Dict[Tuple[str,str], int] = {}
        self.home_lookup: Dict[str, Home] = {h.id: h for h in self.city.homes}

        self._build_ui()
        self._load_map()
        self._draw_static()
        self._initialize_fleet()
        self._refresh_demand(force=True)
        self._refresh_all()
        self.root.after(REAL_TICK_MS, self._tick)

    # UI
    def _build_ui(self):
        self.style = ttk.Style()
        try: self.style.theme_use('clam')
        except tk.TclError: pass
        main=ttk.Frame(self.root,padding=8); main.pack(fill='both',expand=True)
        left=ttk.Frame(main); left.pack(side='left',fill='both',expand=True)
        right=ttk.Frame(main,width=350); right.pack(side='right',fill='y',padx=(8,0))
        self.canvas=tk.Canvas(left,bg='#20242a',highlightthickness=0); self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda e:self._redraw())
        ttk.Label(right,text='SIH26137\nTraffic Simulation Lab',font=('Segoe UI',17,'bold')).pack(anchor='w',pady=(0,10))
        ttk.Label(right,text='Every residential household owns one persistent vehicle. The city clock drives the demand waves.',wraplength=330).pack(anchor='w',pady=(0,10))

        world=ttk.LabelFrame(right,text='1. World / Demand Context',padding=8); world.pack(fill='x',pady=6)
        self.time_var=tk.StringVar(value='07:50:00'); ttk.Label(world,text='World clock').grid(row=0,column=0,sticky='w'); ttk.Label(world,textvariable=self.time_var,font=('Consolas',15,'bold')).grid(row=0,column=1,sticky='e')
        self.day_var=tk.StringVar(value='Monday'); self.day_combo=ttk.Combobox(world,textvariable=self.day_var,values=self.days,state='readonly',width=12); self.day_combo.grid(row=1,column=0,columnspan=2,sticky='ew',pady=4); self.day_combo.bind('<<ComboboxSelected>>',self._day_changed)
        self.weather_var=tk.StringVar(value='Clear'); self.weather_combo=ttk.Combobox(world,textvariable=self.weather_var,values=['Clear','Rain','Summer','Winter'],state='readonly',width=12); self.weather_combo.grid(row=2,column=0,columnspan=2,sticky='ew',pady=4); self.weather_combo.bind('<<ComboboxSelected>>',lambda e:self._weather_changed())
        self.clock_scale=tk.Scale(world,from_=0,to=1439,orient='horizontal',showvalue=False,command=self._clock_changed); self.clock_scale.set(470); self.clock_scale.grid(row=3,column=0,columnspan=2,sticky='ew')
        row=ttk.Frame(world); row.grid(row=4,column=0,columnspan=2,sticky='ew',pady=4)
        self.run_btn=ttk.Button(row,text='▶ Run',command=self.toggle_run); self.run_btn.pack(side='left',fill='x',expand=True,padx=(0,3)); ttk.Button(row,text='↻ Reset',command=self.reset_sim).pack(side='left',fill='x',expand=True)

        metrics=ttk.LabelFrame(right,text='2. Live Traffic State',padding=8); metrics.pack(fill='x',pady=6)
        self.metric_labels={}
        for i,(k,lab) in enumerate([('fleet','Fleet vehicles'),('cars','Vehicles on road'),('avg_speed','Avg speed'),('congestion','Peak load'),('signals','Signals'),('generated','Trips started')]):
            ttk.Label(metrics,text=lab).grid(row=i,column=0,sticky='w'); sv=tk.StringVar(value='0'); ttk.Label(metrics,textvariable=sv,font=('Consolas',10,'bold')).grid(row=i,column=1,sticky='e'); self.metric_labels[k]=sv

        pred=ttk.LabelFrame(right,text='3. Constraint-Driven Prediction',padding=8); pred.pack(fill='x',pady=6)
        self.prediction_var=tk.StringVar(value='Preparing forecast...'); ttk.Label(pred,textvariable=self.prediction_var,wraplength=330).pack(anchor='w')

        test=ttk.LabelFrame(right,text='4. Become a Vehicle — Route Test',padding=8); test.pack(fill='x',pady=6)
        ttk.Label(test,text='Origin').grid(row=0,column=0,sticky='w'); self.origin_var=tk.StringVar(value='LNW'); ttk.Combobox(test,textvariable=self.origin_var,values=list(self.city.nodes),state='readonly',width=16).grid(row=0,column=1,sticky='ew')
        ttk.Label(test,text='Destination').grid(row=1,column=0,sticky='w',pady=4); self.dest_combo=ttk.Combobox(test,values=[f'{b.id} — {b.name}' for b in self.city.buildings.values() if b.kind!='residential'],state='readonly',width=20); self.dest_combo.set('L04 — Mall'); self.dest_combo.grid(row=1,column=1,sticky='ew')
        ttk.Button(test,text='Run NORMAL route',command=lambda:self.start_test('normal')).grid(row=2,column=0,columnspan=2,sticky='ew',pady=3)
        ttk.Button(test,text='Run PREDICTED / OPTIMIZED route',command=lambda:self.start_test('optimized')).grid(row=3,column=0,columnspan=2,sticky='ew',pady=3)
        self.test_status=tk.StringVar(value='The live city is the main experiment. This lets one highlighted vehicle test its route inside that traffic.')
        ttk.Label(test,textvariable=self.test_status,wraplength=330).grid(row=4,column=0,columnspan=2,sticky='w')

        note=ttk.Label(right,text='Traffic lights are independent fixed-time controllers. The routing model only observes their delay and routes around it.',wraplength=330,foreground='#555'); note.pack(anchor='w',pady=8)

    def _load_map(self):
        if MAP_PATH.is_file():
            im=Image.open(MAP_PATH).convert('RGB')
            im=ImageEnhance.Brightness(im).enhance(0.88)
        else:
            # Public source preview: the original supplied map is optional.
            im=Image.new('RGB',(MAP_W,MAP_H),'#b9c5bb')
        self.map_image=im
        self.tk_map=None

    def _screen_scale(self):
        cw=max(100,self.canvas.winfo_width()); ch=max(100,self.canvas.winfo_height()); s=min(cw/MAP_W,ch/MAP_H); ox=(cw-MAP_W*s)/2; oy=(ch-MAP_H*s)/2; return s,ox,oy
    def xy(self,x,y): s,ox,oy=self._screen_scale(); return ox+x*s,oy+y*s

    def _draw_static(self):
        self.canvas.delete('all'); s,ox,oy=self._screen_scale(); size=(max(1,int(MAP_W*s)),max(1,int(MAP_H*s))); im=self.map_image.resize(size,Image.Resampling.LANCZOS); self.tk_map=ImageTk.PhotoImage(im); self.canvas.create_image(ox,oy,image=self.tk_map,anchor='nw',tags='map'); self._draw_overlays()

    def _draw_overlays(self):
        # Prediction layer: dashed future congestion, current state underneath.
        for e in self.city.edges:
            a,b=self.city.nodes[e.a],self.city.nodes[e.b]; x1,y1=self.xy(a.x,a.y); x2,y2=self.xy(b.x,b.y)
            key=(min(e.a,e.b),max(e.a,e.b)); current=self.traffic_counts.get(key,0); future=self.predicted_counts.get(key,current)
            ratio=min(1.5,current/max(1,e.capacity_vph/80)); fratio=min(1.5,future/max(1,e.capacity_vph/80))
            def col(r): return '#2dbd5f' if r<0.5 else ('#f1c40f' if r<0.9 else '#e74c3c')
            width=2 if e.road_type=='local' else (3 if e.road_type=='secondary' else 4)
            self.canvas.create_line(x1,y1,x2,y2,fill=col(ratio),width=width,stipple='gray50',tags='overlay')
            if abs(fratio-ratio)>0.08:
                self.canvas.create_line(x1,y1,x2,y2,fill=col(fratio),width=max(1,width-1),dash=(4,5),tags='overlay')

        # Home markers so it is obvious the fleet originates from households.
        for h in self.city.homes:
            x,y=self.xy(h.x,h.y); self.canvas.create_rectangle(x-3,y-3,x+3,y+3,fill='#f4d7a1',outline='#7b5a35',width=1,tags='overlay')

        # Signals
        for nid,sig in self.city.signals.items():
            x,y=self.xy(self.city.nodes[nid].x,self.city.nodes[nid].y); state=sig.state_at(self.world_seconds)
            fill='#3cff74' if 'GREEN' in state else ('#ffd83d' if 'YELLOW' in state else '#ff4b4b'); r=7
            self.canvas.create_oval(x-r,y-r,x+r,y+r,fill=fill,outline='#111',width=1,tags='overlay'); self.canvas.create_text(x,y-12,text='TL',fill='#111',font=('Segoe UI',7,'bold'),tags='overlay')

        # Destinations
        for b in self.city.buildings.values():
            if b.kind=='residential': continue
            x,y=self.xy(self.city.nodes[b.node].x,self.city.nodes[b.node].y)
            c={'school':'#f6a623','hospital':'#e74c3c','office':'#6c8cff'}.get(b.kind,'#b45cff'); glyph={'school':'S','hospital':'H','office':'O'}.get(b.kind,'L')
            self.canvas.create_oval(x-5,y-5,x+5,y+5,fill=c,outline='white',width=1,tags='overlay'); self.canvas.create_text(x,y+13,text=glyph,fill='#111',font=('Segoe UI',7,'bold'),tags='overlay')

        # Test route.
        if self.test_car and len(self.test_car.route)>1:
            for i in range(len(self.test_car.route)-1):
                a=self.city.nodes[self.test_car.route[i]]; b=self.city.nodes[self.test_car.route[i+1]]; x1,y1=self.xy(a.x,a.y); x2,y2=self.xy(b.x,b.y)
                self.canvas.create_line(x1,y1,x2,y2,fill='#00c8ff',width=6,arrow='last',tags='overlay')

        # ALL vehicles, parked or moving. Parked vehicles remain visible at homes/destinations.
        for c in self.cars:
            px,py=self.car_xy(c); r=4 if c is not self.test_car else 7
            fill='#00eaff' if c is self.test_car else ('#ffffff' if c.active else '#9aa2aa')
            self.canvas.create_oval(px-r,py-r,px+r,py+r,fill=fill,outline='#0b0b0b',width=1,tags='overlay')

    def _redraw(self): self._draw_static()

    def toggle_run(self):
        self.running=not self.running; self.run_btn.config(text='⏸ Pause' if self.running else '▶ Run')

    def reset_sim(self):
        self.running=False; self.run_btn.config(text='▶ Run'); self.world_seconds=7*3600+50*60; self.day_index=0; self.day_var.set('Monday'); self.weather='Clear'; self.weather_var.set('Clear'); self.generated_trips=0
        self.traffic_counts.clear(); self.predicted_counts.clear(); self.test_car=None; self.test_running=False
        self._initialize_fleet(); self._refresh_demand(force=True); self._refresh_all()

    def _initialize_fleet(self):
        self.cars=[]; self.next_car_id=1
        palette=['#ffffff','#ffcc66','#77ddff','#b6ff7a','#ff8fb3','#d9a7ff','#c7f9cc','#ffd6a5']
        for i,h in enumerate(self.city.homes):
            c=Car(self.next_car_id,h.id,h.access_node,h.access_node,[], 'optimized', color=palette[i%len(palette)], parked_at='home')
            self.next_car_id+=1; self.cars.append(c)

    def _day_changed(self,_=None): self.generator.set_context(self.day_var.get()); self.day_index=self.days.index(self.day_var.get()); self._refresh_demand(force=True); self._refresh_all()
    def _weather_changed(self): self.weather=self.weather_var.get(); self._refresh_demand(force=True); self._refresh_all()
    def _clock_changed(self,val):
        if self.running: return
        self.world_seconds=int(float(val)*60); self._refresh_demand(force=True); self._refresh_all()

    def _refresh_demand(self, force=False):
        if not force and 0 <= self.world_seconds-self.last_demand_refresh < 60:
            return
        self.last_demand_refresh=self.world_seconds
        # Synchronize current context first.
        self.generator.set_context(self.day_var.get())
        # Refresh only parked vehicles. Moving vehicles keep their routes until completion.
        for c in self.cars:
            if c.active or c.source == 'test':
                continue
            home=self.home_lookup[c.home_id]
            goals=self.generator.desired_trip(home,self.world_seconds,self.weather,c.current_node,c.parked_at)
            if not goals:
                continue
            # Avoid repeatedly sending a car to the same place during the same phase.
            if goals[0] == c.current_node and len(goals)==1:
                continue
            counts=dict(self.traffic_counts)
            route=self.router.shortest_path(c.current_node,goals[0],counts,self.world_seconds,optimized=True)
            if len(route)>1:
                self._launch_household_trip(c,route,goals)

        # Predict 20 minutes ahead from the active household targets without moving cars.
        self._build_prediction_forecast()

    def _launch_household_trip(self,c:Car,route:List[str],goals:List[str]):
        home=self.home_lookup[c.home_id]
        c.route=route; c.edge_index=0; c.progress_m=0; c.active=True; c.destination=goals[0]; c.trip_queue=list(goals[1:]); c.parked_at='moving'; c.home_phase=(c.current_node==home.access_node and c.parked_at!='destination')
        c.home_phase = (c.current_node == home.access_node and c.parked_at == 'moving' and c.travel_seconds == 0 and home.id == c.home_id and c.progress_m == 0 and c.distance_m == 0)
        # A home departure gets a visible 2-second animation from the exact home marker.
        if c.current_node == home.access_node and c.parked_at == 'moving':
            # Only use home animation when source was home.
            c.home_phase = True
            c.home_progress = 0.0
        c.reset_metrics(); self.generated_trips += 1

    def _build_prediction_forecast(self):
        future_counts={}
        future_time=self.world_seconds+20*60
        for h in self.city.homes:
            # Assume a parked household reaches its next demand state; moving vehicles are approximated by their current route.
            c=next((x for x in self.cars if x.home_id==h.id),None)
            if not c: continue
            start=c.current_node
            if c.active and len(c.route)>1:
                for a,b in zip(c.route[c.edge_index:],c.route[c.edge_index+1:]):
                    key=(min(a,b),max(a,b)); future_counts[key]=future_counts.get(key,0)+1
                continue
            goals=self.generator.desired_trip(h,future_time,self.weather,start,c.parked_at)
            if goals:
                p=self.router.shortest_path(start,goals[0],future_counts,future_time,optimized=True)
                for a,b in zip(p,p[1:]):
                    key=(min(a,b),max(a,b)); future_counts[key]=future_counts.get(key,0)+1
        self.predicted_counts=future_counts

    def _tick(self):
        if self.running:
            self.world_seconds += int(SIM_SECONDS_PER_TICK)
            if self.world_seconds>=86400:
                self.world_seconds%=86400; self.day_index=(self.day_index+1)%7; self.day_var.set(self.days[self.day_index]); self.generator.set_context(self.days[self.day_index])
            self._refresh_demand()
            self._update_cars(SIM_SECONDS_PER_TICK)
        self._refresh_all(); self.root.after(REAL_TICK_MS,self._tick)

    def _edge_lookup(self,a,b):
        for v,e in self.city.neighbors(a):
            if v==b: return e
        return None

    def _update_cars(self,dt):
        counts={}
        for c in self.cars:
            if c.active and c.edge_index<len(c.route)-1:
                a,b=c.route[c.edge_index],c.route[c.edge_index+1]; key=(min(a,b),max(a,b)); counts[key]=counts.get(key,0)+1
        self.traffic_counts=counts

        for c in self.cars:
            if not c.active: continue
            c.travel_seconds += dt
            if c.home_phase:
                c.home_progress += dt/HOME_DEPARTURE_SECONDS
                if c.home_progress < 1.0:
                    continue
                c.home_phase=False

            if c.edge_index>=len(c.route)-1:
                c.active=False; c.current_node=c.destination; c.parked_at='node'; c.route=[]
                # Continue a multi-stop chain immediately on the next demand update.
                if c.trip_queue:
                    goal=c.trip_queue.pop(0); route=self.router.shortest_path(c.current_node,goal,self.traffic_counts,self.world_seconds,optimized=True)
                    if len(route)>1:
                        c.route=route; c.edge_index=0; c.progress_m=0; c.active=True; c.destination=goal; c.parked_at='moving'
                continue

            a,b=c.route[c.edge_index],c.route[c.edge_index+1]; e=self._edge_lookup(a,b)
            if not e: c.active=False; continue
            ratio=self.router.congestion_ratio(e,self.traffic_counts)
            speed_mps=(e.speed_kmh*1000/3600.0)*max(0.25,1.0-0.7*ratio)*c.speed_factor
            if e.signal:
                delay=self.router.signal_delay(e,self.world_seconds,a)
                if delay>0 and c.progress_m<0.12*e.length_m:
                    c.wait_seconds += dt; c.stops += 1; speed_mps=0
            c.progress_m += speed_mps*dt; c.distance_m += speed_mps*dt
            if c.progress_m>=e.length_m:
                c.current_node=b; c.edge_index+=1; c.progress_m=0
                if c.current_node==c.destination:
                    c.active=False; c.parked_at='node'
                    if c is not self.test_car: c.route=[]

        # Test vehicle has its own finish lifecycle.
        if self.test_car and not self.test_car.active and self.test_running:
            self.finish_test()

    def car_xy(self,c):
        home=self.home_lookup.get(c.home_id)
        if home and not c.active and c.parked_at=='home':
            return self.xy(home.x,home.y)
        if home and c.home_phase:
            n=self.city.nodes[c.current_node]; t=min(1.0,max(0.0,c.home_progress)); return self.xy(home.x+(n.x-home.x)*t,home.y+(n.y-home.y)*t)
        if c.edge_index>=len(c.route)-1:
            n=self.city.nodes[c.current_node]; return self.xy(n.x,n.y)
        a=self.city.nodes[c.route[c.edge_index]]; b=self.city.nodes[c.route[c.edge_index+1]]; t=min(1,max(0,c.progress_m/max(1,math.hypot(a.x-b.x,a.y-b.y)))); return self.xy(a.x+(b.x-a.x)*t,a.y+(b.y-a.y)*t)

    # testing system
    def _get_test_destination(self):
        txt=self.dest_combo.get().split(' — ')[0].strip(); return self.city.buildings.get(txt)
    def _current_counts_for_test(self): return dict(self.traffic_counts)

    def start_test(self,mode):
        if self.test_running:
            messagebox.showinfo('Test running','Wait for the current test vehicle to finish.'); return
        b=self._get_test_destination()
        if not b: messagebox.showerror('Destination','Choose a valid destination.'); return
        start=self.origin_var.get(); counts=self._current_counts_for_test(); path=self.router.shortest_path(start,b.node,counts,self.world_seconds,optimized=(mode=='optimized'))
        if not path: messagebox.showerror('Route','No route exists between these points.'); return
        # Replace any previous highlight vehicle with a standalone test car.
        self.test_mode=mode; self.test_start=start; self.test_goal=b.node
        c=Car(999999,'__TEST__',start,b.node,path,mode,color='#00eaff',source='test',vehicle_class='test',parked_at='moving')
        c.reset_metrics(); c.active=True; self.test_car=c; self.cars.append(c); self.test_running=True
        self.test_status.set(f'Running {mode.upper()} route inside the live traffic: {start} → {b.name}'); self.running=True; self.run_btn.config(text='⏸ Pause')

    def finish_test(self):
        c=self.test_car; elapsed=max(c.travel_seconds,0.001); result={'time_s':elapsed,'distance_m':c.distance_m,'wait_s':c.wait_seconds,'stops':c.stops,'path':list(c.route),'mode':self.test_mode}; self.test_running=False
        if c in self.cars: self.cars.remove(c)
        self.test_car=None; self.last_test_result=result; self.test_status.set(f'{self.test_mode.title()} test finished: {elapsed:.0f} s, {result["distance_m"]:.0f} m, signal wait {result["wait_s"]:.0f} s. Stops are sampled wait events.')

    def _refresh_all(self):
        h=int((self.world_seconds%86400)//3600); m=int((self.world_seconds%3600)//60); s=int(self.world_seconds%60); self.time_var.set(f'{h:02d}:{m:02d}:{s:02d}')
        active=[c for c in self.cars if c.active]
        speeds=[]
        for c in active:
            if c.edge_index<len(c.route)-1:
                e=self._edge_lookup(c.route[c.edge_index],c.route[c.edge_index+1]);
                if e: speeds.append(e.speed_kmh)
        avg=sum(speeds)/len(speeds) if speeds else 0
        peak=max((self.router.congestion_ratio(e,self.traffic_counts) for e in self.city.edges),default=0)
        future_peak=max((self.router.congestion_ratio(e,self.predicted_counts) for e in self.city.edges),default=0)
        self.metric_labels['fleet'].set(str(len([c for c in self.cars if c.home_id!='__TEST__'])))
        self.metric_labels['cars'].set(str(len(active)))
        self.metric_labels['avg_speed'].set(f'{avg:.0f} km/h')
        self.metric_labels['congestion'].set(f'{peak*100:.0f}% → {future_peak*100:.0f}%')
        self.metric_labels['signals'].set(str(len(self.city.signals)))
        self.metric_labels['generated'].set(str(self.generated_trips))
        hour=(self.world_seconds%86400)/3600.0
        state='School departure wave' if self.generator.is_workday() and 5.75<=hour<7.30 else ('Office arrival wave' if self.generator.is_workday() and 7.45<=hour<9.30 else ('School return wave' if self.generator.is_workday() and 13.75<=hour<15.30 else ('Office return wave' if self.generator.is_workday() and 16.75<=hour<19.45 else ('Weekend leisure demand' if not self.generator.is_workday() else 'Mixed / low-demand period'))))
        self.prediction_var.set(f'Current regime: {state}\nForecast horizon: +20 simulated minutes\nDashed road overlay = predicted load.')
        self._draw_static()

if __name__=='__main__':
    app_root=tk.Tk(); TrafficApp(app_root); app_root.mainloop()
