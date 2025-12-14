from flask import Flask, render_template, request, redirect, url_for
import requests
import pytz
from datetime import datetime, timedelta, time, timezone


app = Flask(__name__)

CHANNEL_ID = "3110743"
API_KEY = "NEZILXZXJRMWZEIB"

TEMP_FIELD = 1  
HUM_FIELD  = 2
HELMET_FIELD = 6
ACCX_FIELD = 4
ACCY_FIELD = 5
LAT_FIELD = 7
LON_FIELD = 8
IST = pytz.timezone("Asia/Kolkata")

WORK_START = time(9, 0, 0)
WORK_END = time(18, 0, 0)

def fetch_field(field_no):
    url = f"https://api.thingspeak.com/channels/{CHANNEL_ID}/fields/{field_no}.json?api_key={API_KEY}&results=8000"
    return requests.get(url).json()["feeds"]

def index_by_timestamp(feeds, field_no):
    data = {}
    for f in feeds:
        try:
            t = datetime.fromisoformat(f["created_at"].replace("Z", "+00:00"))
            minute_key = t.replace(second=0)
            val = f.get(f"field{field_no}")
            data[minute_key] = float(val) if val else 0
        except:
            continue
    return data

def fetch_latest_value(field_no):
    url = f"https://api.thingspeak.com/channels/{CHANNEL_ID}/fields/{field_no}/last.json?api_key={API_KEY}"
    response = requests.get(url).json()

    value = response.get(f"field{field_no}")
    return round(float(value), 1) if value else 0


# code for buttton status 

def fetch_last_24_hours():
    end = datetime.utcnow()
    start = end - timedelta(hours=24)

    url = (
        f"https://api.thingspeak.com/channels/{CHANNEL_ID}/feeds.json?"
        f"api_key={API_KEY}"
        f"&start={start.strftime('%Y-%m-%d%%20%H:%M:%S')}"
        f"&end={end.strftime('%Y-%m-%d%%20%H:%M:%S')}"
    )

    response = requests.get(url)
    return response.json()["feeds"]



def extract_button_status_24h():
    feeds = fetch_last_24_hours()

    timestamps = []
    values = []

    for f in feeds:
        try:
            # Parse UTC timestamp
            t_utc = datetime.fromisoformat(f["created_at"].replace("Z", "+00:00"))

            # Convert to server's local timezone
            t_local = t_utc.astimezone()

            timestamps.append(t_local.strftime("%H:%M"))

            val = f.get("field6")
            if val is None:
                continue

            values.append(int(float(val)))
        except:
            continue

    return timestamps, values



# Accelerometer Code


WORK_START = time(9, 0, 0)   # 9 AM IST
WORK_END   = time(18, 0, 0)  # 6 PM IST

def calculate_pie_chart_data():
    """
    Merged function:
    - Uses last 24 hours data
    - Converts timestamps to IST
    - Counts working time only inside 9–6 IST
    - Working only if BUTTON=1 AND MOVEMENT=1
    """

    # Fetch feeds
    feeds_button = fetch_field(HELMET_FIELD)
    feeds_accx   = fetch_field(ACCX_FIELD)
    feeds_accy   = fetch_field(ACCY_FIELD)

    # Convert feed → { timestamp: value }
    button = index_by_timestamp(feeds_button, HELMET_FIELD)
    accx   = index_by_timestamp(feeds_accx, ACCX_FIELD)
    accy   = index_by_timestamp(feeds_accy, ACCY_FIELD)

    # Last 24 hours range
    now_utc = datetime.utcnow().replace(tzinfo=pytz.utc)
    start_utc = now_utc - timedelta(hours=24)

    working_minutes = 0

    # Combine timestamps
    all_times = set(button.keys()) | set(accx.keys()) | set(accy.keys())

    for ts_utc in all_times:

        # Only last 24 hours
        if ts_utc < start_utc:
            continue

        # Convert to IST
        ts_ist = ts_utc.astimezone(IST)

        # Count only inside 9–6 work window
        if not (WORK_START <= ts_ist.time() <= WORK_END):
            continue

        # Helmet button
        btn = 1 if button.get(ts_utc, 0) == 1 else 0

        # Accelerometer movement
        ax = float(accx.get(ts_utc, 0))
        ay = float(accy.get(ts_utc, 0))
        movement = 1 if abs(ax) > 0.3 or abs(ay) > 0.3 else 0

        # Working logic
        if btn == 1 and movement == 1:
            working_minutes += 1

    # Working window is always 9 hours (540 min)
    total_minutes = 9 * 60
    not_working_minutes = total_minutes - working_minutes

    return working_minutes, not_working_minutes



# @app.route("/")
@app.route("/", methods=["GET", "POST"])
def login():
    error = None

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        if username == "admin" and password == "admin":
            return redirect(url_for("dashboard"))
        else:
            error = "Invalid Login ID or Password"

    return render_template("login.html", error=error)



@app.route("/dashboard")
def dashboard():

    # Fetch all fields
    helmet_feed = fetch_field(HELMET_FIELD)
    accx_feed = fetch_field(ACCX_FIELD)
    accy_feed = fetch_field(ACCY_FIELD)
    lat_feed = fetch_field(LAT_FIELD)
    lon_feed = fetch_field(LON_FIELD)
    latest_temp = fetch_latest_value(TEMP_FIELD)
    latest_humidity = fetch_latest_value(HUM_FIELD)

    

    helmet = index_by_timestamp(helmet_feed, HELMET_FIELD)
    accx = index_by_timestamp(accx_feed, ACCX_FIELD)
    accy = index_by_timestamp(accy_feed, ACCY_FIELD)
    button_labels, button_values = extract_button_status_24h()
    working_pie, not_working_pie = calculate_pie_chart_data()



    # GPS lists
    latitudes = []
    longitudes = []

    for f in lat_feed:
        try:
            latitudes.append(float(f["field7"]))
        except:
            continue

    for f in lon_feed:
        try:
            longitudes.append(float(f["field8"]))
        except:
            continue

    # Working Hours Calculation
    today = datetime.utcnow().date()
    last_7_days = [(today - timedelta(days=i)) for i in range(6, -1, -1)]
    work_minutes_per_day = {day: 0 for day in last_7_days}

    all_times = set(helmet.keys()) | set(accx.keys()) | set(accy.keys())

    # for ts in all_times:
    #     date_only = ts.date()

    #     if date_only not in work_minutes_per_day:
    #         continue

    #     if not (WORK_START <= ts.time() <= WORK_END):
    #         continue

    for ts in all_times:
        ts_ist = ts.astimezone(IST)
        date_only = ts_ist.date()

        if date_only not in work_minutes_per_day:
            continue

        # WORK WINDOW CHECK IN IST
        if not (WORK_START <= ts_ist.time() <= WORK_END):
            continue


        helmet_val = 1 if helmet.get(ts, 0) == 1 else 0
        acc_x = float(accx.get(ts, 0))
        acc_y = float(accy.get(ts, 0))

        # Detect small movement
        movement = 1 if abs(acc_x) > 0.3 or abs(acc_y) > 0.3 else 0

        if helmet_val == 1 and movement == 1:
            work_minutes_per_day[date_only] += 1
    # labels and values
    labels = [day.strftime("%d-%m") for day in last_7_days]
    values = [round(work_minutes_per_day[day] / 60) for day in last_7_days]

    # ACCELEROMETER GRAPH DATA
    acc_timestamps = []
    acc_status = []

    for ts_utc in accx.keys():   # accx is accelerometer X dictionary
        ts_ist = ts_utc.astimezone(IST)
        acc_timestamps.append(ts_ist.strftime("%H:%M:%S"))

        ax = float(accx.get(ts_utc, 0))
        ay = float(accy.get(ts_utc, 0))

        # movement detection
        movement = 1 if abs(ax) > 0.3 or abs(ay) > 0.3 else 0
        acc_status.append(movement)



    return render_template(
        "dashboard.html",
        labels=labels,
        values=values,
        latitudes=latitudes,
        longitudes=longitudes,
        button_labels=button_labels,
        button_values=button_values,
        acc_timestamps=acc_timestamps,        
        acc_status=acc_status,
        working_pie=working_pie,
        not_working_pie=not_working_pie,
        latest_temp=latest_temp,
        latest_humidity=latest_humidity

        )



    



if __name__ == "__main__":
    app.run
    



