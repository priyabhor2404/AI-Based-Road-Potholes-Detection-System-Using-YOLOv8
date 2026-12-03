import os
import cv2
import csv
import json
import sqlite3
import smtplib
import threading
import requests
import numpy as np
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from PIL import Image, ImageTk
from ultralytics import YOLO
from datetime import datetime
from email.message import EmailMessage

# =========================================================
# CONFIGURATION
# =========================================================

YOLO_MODEL_PATH = "weights/best.pt"

CONF_THRESHOLD = 0.45
SEND_EMAIL_EVERY_N_FRAMES = 20

OUTPUT_DIR = "pothole_results"
SNAPSHOT_DIR = os.path.join(OUTPUT_DIR, "captured_pothole_images")
FRAME_DIR = os.path.join(OUTPUT_DIR, "extracted_frames")

DB_PATH = os.path.join(OUTPUT_DIR, "pothole_detection_data.db")
CSV_REPORT_PATH = os.path.join(OUTPUT_DIR, "pothole_detection_report.csv")
TXT_REPORT_PATH = os.path.join(OUTPUT_DIR, "pothole_detection_summary.txt")
OUTPUT_VIDEO_PATH = os.path.join(OUTPUT_DIR, "marked_pothole_output.mp4")

PIXELS_PER_METER = 450

# =========================================================
# STATIC EMAIL CONFIGURATION
# =========================================================
# Use Gmail App Password, not normal Gmail password.
# For safety, create a fresh Gmail App Password and paste it below.

EMAIL_ENABLED = True

SENDER_EMAIL = "priyabhor2404@gmail.com"
SENDER_APP_PASSWORD = "fvik qmwo syju pctv"
RECEIVER_EMAIL = "archanabhor0286@gmail.com"

SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(SNAPSHOT_DIR, exist_ok=True)
os.makedirs(FRAME_DIR, exist_ok=True)

# =========================================================
# LOAD YOLO MODEL
# =========================================================

try:
    model = YOLO(YOLO_MODEL_PATH)
except Exception as e:
    model = None
    print("YOLO model loading error:", e)


# =========================================================
# GET LOCATION
# =========================================================

def get_location():
    try:
        url = "http://api.ipstack.com/check?access_key=fa30d8f72d24463e8ed474cde1859840"
        response = requests.get(url, timeout=10)
        data = json.loads(response.text)

        return (
            data.get("latitude", "NA"),
            data.get("longitude", "NA"),
            data.get("city", "Unknown"),
            data.get("region_name", "Unknown"),
            data.get("country_name", "Unknown")
        )

    except Exception as e:
        print("Location error:", e)
        return "NA", "NA", "NA", "NA", "NA"


# =========================================================
# UNIQUE POTHOLE TRACKER
# =========================================================

class PotholeTracker:
    def __init__(self, max_distance=90, iou_threshold=0.25, max_lost_frames=60):
        self.next_id = 1
        self.tracks = {}
        self.max_distance = max_distance
        self.iou_threshold = iou_threshold
        self.max_lost_frames = max_lost_frames

    def get_center(self, bbox):
        x1, y1, x2, y2 = bbox
        return ((x1 + x2) // 2, (y1 + y2) // 2)

    def center_distance(self, c1, c2):
        return np.sqrt((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2)

    def calculate_iou(self, box_a, box_b):
        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b

        ix1 = max(ax1, bx1)
        iy1 = max(ay1, by1)
        ix2 = min(ax2, bx2)
        iy2 = min(ay2, by2)

        inter_w = max(0, ix2 - ix1)
        inter_h = max(0, iy2 - iy1)
        inter_area = inter_w * inter_h

        area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
        area_b = max(1, (bx2 - bx1) * (by2 - by1))

        union_area = area_a + area_b - inter_area
        return inter_area / union_area

    def update(self, bbox, frame_number, used_ids):
        center = self.get_center(bbox)
        best_id = None
        best_score = -1

        for track_id, track in self.tracks.items():
            if track_id in used_ids:
                continue

            old_bbox = track["bbox"]
            old_center = track["center"]

            iou = self.calculate_iou(bbox, old_bbox)
            distance = self.center_distance(center, old_center)

            if iou >= self.iou_threshold or distance <= self.max_distance:
                score = iou + max(0, 1 - distance / self.max_distance)

                if score > best_score:
                    best_score = score
                    best_id = track_id

        if best_id is None:
            track_id = self.next_id
            self.next_id += 1

            self.tracks[track_id] = {
                "bbox": bbox,
                "center": center,
                "last_seen": frame_number,
                "depth_cm": None,
                "area_m2": None,
                "cost": None,
                "snapshot_path": None
            }

            return track_id, True

        self.tracks[best_id]["bbox"] = bbox
        self.tracks[best_id]["center"] = center
        self.tracks[best_id]["last_seen"] = frame_number

        return best_id, False

    def remove_old_tracks(self, frame_number):
        remove_ids = []

        for track_id, track in self.tracks.items():
            if frame_number - track["last_seen"] > self.max_lost_frames:
                remove_ids.append(track_id)

        for track_id in remove_ids:
            del self.tracks[track_id]


# =========================================================
# DATABASE
# =========================================================

def init_database():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pothole_records_v5 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            detected_time TEXT,
            video_path TEXT,
            frame_number INTEGER,
            pothole_id INTEGER,
            confidence REAL,
            x1 INTEGER,
            y1 INTEGER,
            x2 INTEGER,
            y2 INTEGER,
            depth_cm REAL,
            area_m2 REAL,
            estimated_cost REAL,
            latitude TEXT,
            longitude TEXT,
            city TEXT,
            region_name TEXT,
            country_name TEXT,
            snapshot_path TEXT
        )
    """)

    conn.commit()
    conn.close()


def insert_record(data):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO pothole_records_v5 (
            detected_time, video_path, frame_number, pothole_id,
            confidence, x1, y1, x2, y2,
            depth_cm, area_m2, estimated_cost,
            latitude, longitude, city, region_name, country_name,
            snapshot_path
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, data)

    conn.commit()
    conn.close()


# =========================================================
# DEPTH + AREA CALCULATION
# =========================================================

def estimate_depth_and_area(frame, x1, y1, x2, y2):
    h, w = frame.shape[:2]

    x1 = max(0, x1)
    y1 = max(0, y1)
    x2 = min(w, x2)
    y2 = min(h, y2)

    roi = frame[y1:y2, x1:x2]

    if roi.size == 0:
        return 0.0, 0.0

    roi_h, roi_w = roi.shape[:2]

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)

    sobel_x = cv2.Sobel(blur, cv2.CV_64F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(blur, cv2.CV_64F, 0, 1, ksize=3)
    gradient_mag = cv2.magnitude(sobel_x, sobel_y)
    gradient_score = np.mean(gradient_mag) / 255.0

    edges = cv2.Canny(blur, 50, 150)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    contour_area = 0

    if contours:
        contour_area = max(cv2.contourArea(c) for c in contours)

    bbox_pixel_area = roi_w * roi_h
    contour_ratio = contour_area / bbox_pixel_area if bbox_pixel_area > 0 else 0

    area_m2 = (bbox_pixel_area / (PIXELS_PER_METER ** 2)) * max(0.45, contour_ratio)

    depth_cm = 3 + gradient_score * 22 + contour_ratio * 18
    depth_cm = max(2.0, min(depth_cm, 40.0))

    return round(depth_cm, 2), round(area_m2, 3)


# =========================================================
# REPAIR COST CALCULATION
# =========================================================

def estimate_repair_cost(depth_cm, area_m2):
    """
    Approximate repair cost formula.
    Cost is calculated one time only for each unique pothole ID.
    """

    base_charge = 500
    area_rate_per_m2 = 2500
    depth_rate_per_cm = 80

    cost = base_charge + (area_m2 * area_rate_per_m2) + (depth_cm * depth_rate_per_cm)

    if depth_cm >= 25:
        cost *= 1.50
    elif depth_cm >= 15:
        cost *= 1.30
    elif depth_cm >= 8:
        cost *= 1.15

    cost = max(cost, 500)

    return round(cost, 2)


# =========================================================
# MAIL SENDING - 20 FRAME BATCH
# =========================================================

def is_email_ready():
    if not EMAIL_ENABLED:
        return False

    if not SENDER_EMAIL.strip():
        return False

    if not RECEIVER_EMAIL.strip():
        return False

    if not SENDER_APP_PASSWORD.strip():
        return False

    if SENDER_APP_PASSWORD == "PASTE_NEW_GMAIL_APP_PASSWORD_HERE":
        return False

    return True


def send_batch_email_alert(
    batch_records,
    start_frame,
    end_frame,
    total_unique_potholes,
    total_repair_cost,
    latitude,
    longitude,
    city,
    region_name,
    country_name
):
    try:
        if not is_email_ready():
            print("Email skipped: static email configuration is missing.")
            return False

        if len(batch_records) == 0:
            print(f"Email skipped: no potholes detected from frame {start_frame} to {end_frame}.")
            return False

        batch_cost = round(sum(record["cost"] for record in batch_records), 2)

        msg = EmailMessage()
        msg["Subject"] = f"Road Pothole Alert - 20 Frame Batch {start_frame} to {end_frame}"
        msg["From"] = SENDER_EMAIL.strip()
        msg["To"] = RECEIVER_EMAIL.strip()

        pothole_lines = []

        for record in batch_records:
            pothole_lines.append(
                f"Pothole ID: {record['pothole_id']} | "
                f"Frame: {record['frame_number']} | "
                f"Depth: {record['depth_cm']} cm | "
                f"Area: {record['area_m2']} m2 | "
                f"Cost: Rs. {record['cost']}"
            )

        body = f"""
Road Pothole Detection Alert


Potholes Detected in this Batch: {len(batch_records)}
Batch Repair Cost: Rs. {batch_cost}

Overall Unique Potholes Till Now: {total_unique_potholes}
Overall Total Repair Cost Till Now: Rs. {round(total_repair_cost, 2)}

Location Details:
Latitude: {latitude}
Longitude: {longitude}
City: {city}
Region: {region_name}
Country: {country_name}

Detected Pothole Details:
{chr(10).join(pothole_lines)}


Detected Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Attached image is the latest detected pothole image from this batch.
"""

        msg.set_content(body)

        latest_snapshot = batch_records[-1].get("snapshot_path")

        if latest_snapshot and os.path.exists(latest_snapshot):
            with open(latest_snapshot, "rb") as file:
                img_data = file.read()

            msg.add_attachment(
                img_data,
                maintype="image",
                subtype="jpeg",
                filename=os.path.basename(latest_snapshot)
            )

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(SENDER_EMAIL.strip(), SENDER_APP_PASSWORD.strip())
            smtp.send_message(msg)

        print(f"20-frame batch email sent successfully: {start_frame} to {end_frame}")
        return True

    except Exception as e:
        print("Batch email sending error:", e)
        return False


# =========================================================
# FINAL SUMMARY MAIL AFTER VIDEO COMPLETE
# =========================================================

def send_final_summary_email(
    frame_number,
    total_unique_potholes,
    total_repair_cost,
    email_success_count,
    email_failed_count,
    latitude,
    longitude,
    city,
    region_name,
    country_name
):
    try:
        if not is_email_ready():
            print("Final summary email skipped: static email configuration is missing.")
            return False

        msg = EmailMessage()
        msg["Subject"] = "Road Pothole Detection Final Summary Report"
        msg["From"] = SENDER_EMAIL.strip()
        msg["To"] = RECEIVER_EMAIL.strip()

        body = f"""
Road Pothole Detection Final Summary Report

Video Processing Completed Successfully.

Total Frames Processed: {frame_number}
Total Unique Potholes Detected: {total_unique_potholes}
Total Estimated Repair Cost: Rs. {round(total_repair_cost, 2)}

Batch Email Sent Count: {email_success_count}
Batch Email Failed Count: {email_failed_count}

Location Details:
Latitude: {latitude}
Longitude: {longitude}
City: {city}
Region: {region_name}
Country: {country_name}

Output Files:
Marked Video: {OUTPUT_VIDEO_PATH}
CSV Report: {CSV_REPORT_PATH}
Text Summary Report: {TXT_REPORT_PATH}
Database: {DB_PATH}

Mail Rule:
1. Batch mail sent after every {SEND_EMAIL_EVERY_N_FRAMES} frames if potholes were detected.
2. This final summary mail is sent after complete video processing.

Completed Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
"""

        msg.set_content(body)

        if os.path.exists(TXT_REPORT_PATH):
            with open(TXT_REPORT_PATH, "rb") as file:
                report_data = file.read()

            msg.add_attachment(
                report_data,
                maintype="text",
                subtype="plain",
                filename=os.path.basename(TXT_REPORT_PATH)
            )

        if os.path.exists(CSV_REPORT_PATH):
            with open(CSV_REPORT_PATH, "rb") as file:
                csv_data = file.read()

            msg.add_attachment(
                csv_data,
                maintype="text",
                subtype="csv",
                filename=os.path.basename(CSV_REPORT_PATH)
            )

        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(SENDER_EMAIL.strip(), SENDER_APP_PASSWORD.strip())
            smtp.send_message(msg)

        print("Final summary email sent successfully.")
        return True

    except Exception as e:
        print("Final summary email sending error:", e)
        return False


# =========================================================
# DRAW POTHOLE BOX
# =========================================================

def draw_pothole_box(frame, x1, y1, x2, y2, pothole_id, confidence, depth_cm, area_m2, cost):
    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 3)

    label1 = f"Pothole ID: {pothole_id} | Conf: {confidence:.2f}"
    label2 = f"Depth: {depth_cm} cm | Area: {area_m2} m2 | Cost: Rs.{cost}"

    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.55
    thickness = 2

    y_label = max(y1 - 45, 30)

    cv2.rectangle(frame, (x1, y_label - 25), (x1 + 640, y_label + 35), (0, 0, 255), -1)
    cv2.putText(frame, label1, (x1 + 5, y_label), font, scale, (255, 255, 255), thickness)
    cv2.putText(frame, label2, (x1 + 5, y_label + 25), font, scale, (255, 255, 255), thickness)

    center_x = int((x1 + x2) / 2)
    center_y = int((y1 + y2) / 2)
    cv2.circle(frame, (center_x, center_y), 5, (0, 255, 255), -1)

    return frame


# =========================================================
# CSV REPORT
# =========================================================

def create_csv_header():
    with open(CSV_REPORT_PATH, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        writer.writerow([
            "Detected Time",
            "Video Path",
            "Frame Number",
            "Unique Pothole ID",
            "Confidence",
            "Depth cm",
            "Area m2",
            "Estimated Repair Cost",
            "Latitude",
            "Longitude",
            "City",
            "Region",
            "Country",
            "Snapshot Path"
        ])


def append_csv_row(row):
    with open(CSV_REPORT_PATH, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(row)


# =========================================================
# GUI UPDATE HELPERS
# =========================================================

def set_status(text, color="#00ffcc"):
    root.after(0, lambda: status_label.config(text=text, fg=color))


def update_progress(value):
    root.after(0, lambda: progress.config(value=value))


def update_detail(label, value):
    root.after(0, lambda: label.config(text=str(value)))


def enable_button():
    root.after(0, lambda: run_btn.config(state="normal", text="▶ SELECT VIDEO AND RUN"))


def disable_button():
    root.after(0, lambda: run_btn.config(state="disabled", text="⏳ PROCESSING..."))


def update_preview(frame):
    try:
        label_w = video_label.winfo_width()
        label_h = video_label.winfo_height()

        if label_w < 700:
            label_w = 900

        if label_h < 450:
            label_h = 580

        frame_h, frame_w = frame.shape[:2]
        scale = min(label_w / frame_w, label_h / frame_h)

        new_w = int(frame_w * scale)
        new_h = int(frame_h * scale)

        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(frame_rgb)

        try:
            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        except Exception:
            img = img.resize((new_w, new_h), Image.LANCZOS)

        imgtk = ImageTk.PhotoImage(image=img)
        video_label.imgtk = imgtk
        video_label.config(image=imgtk, text="")

    except Exception as e:
        print("Preview error:", e)


# =========================================================
# LOCATION REFRESH
# =========================================================

def refresh_location():
    def task():
        set_status("📍 Fetching live location...", "#ffff00")

        latitude, longitude, city, region_name, country_name = get_location()

        update_detail(latitude_value, latitude)
        update_detail(longitude_value, longitude)
        update_detail(city_value, city)
        update_detail(region_value, region_name)
        update_detail(country_value, country_name)

        set_status("✅ Location fetched successfully", "#00ffcc")

    threading.Thread(target=task, daemon=True).start()


# =========================================================
# VIDEO PROCESSING
# =========================================================

def process_video(video_path):
    try:
        if model is None:
            root.after(0, lambda: messagebox.showerror(
                "Model Error",
                "YOLO model not loaded. Please check best.pt path."
            ))
            enable_button()
            return

        init_database()
        create_csv_header()

        latitude, longitude, city, region_name, country_name = get_location()

        update_detail(latitude_value, latitude)
        update_detail(longitude_value, longitude)
        update_detail(city_value, city)
        update_detail(region_value, region_name)
        update_detail(country_value, country_name)

        cap = cv2.VideoCapture(video_path)

        if not cap.isOpened():
            set_status("❌ Unable to open selected video.", "#ff4d4d")
            enable_button()
            return

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)

        if fps == 0 or fps is None:
            fps = 20

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        writer = cv2.VideoWriter(
            OUTPUT_VIDEO_PATH,
            cv2.VideoWriter_fourcc(*"mp4v"),
            fps,
            (width, height)
        )

        tracker = PotholeTracker()

        frame_number = 0
        total_unique_potholes = 0

        unique_pothole_costs = {}
        unique_costed_ids = set()

        email_success_count = 0
        email_failed_count = 0
        final_email_sent = 0
        final_email_failed = 0

        batch_start_frame = 1
        batch_records = []

        set_status("🔄 Processing video and detecting potholes...", "#00ffff")

        while True:
            ret, frame = cap.read()

            if not ret:
                break

            frame_number += 1
            used_ids_this_frame = set()
            current_frame_detections = 0

            if frame_number % 30 == 0:
                frame_save_path = os.path.join(FRAME_DIR, f"frame_{frame_number}.jpg")
                cv2.imwrite(frame_save_path, frame)

            results = model.predict(frame, conf=CONF_THRESHOLD, verbose=False)

            last_pothole_id = "-"
            last_depth = "-"
            last_area = "-"
            last_cost = "-"

            for result in results:
                if result.boxes is None:
                    continue

                for box in result.boxes:
                    confidence = float(box.conf[0])

                    if confidence < CONF_THRESHOLD:
                        continue

                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    bbox = (x1, y1, x2, y2)

                    pothole_id, is_new_id = tracker.update(
                        bbox,
                        frame_number,
                        used_ids_this_frame
                    )

                    used_ids_this_frame.add(pothole_id)
                    current_frame_detections += 1

                    if pothole_id not in unique_costed_ids:
                        depth_cm, area_m2 = estimate_depth_and_area(frame, x1, y1, x2, y2)
                        cost = estimate_repair_cost(depth_cm, area_m2)

                        snapshot_path = os.path.join(
                            SNAPSHOT_DIR,
                            f"pothole_id_{pothole_id}_frame_{frame_number}.jpg"
                        )

                        temp_frame = frame.copy()
                        temp_frame = draw_pothole_box(
                            temp_frame,
                            x1, y1, x2, y2,
                            pothole_id,
                            confidence,
                            depth_cm,
                            area_m2,
                            cost
                        )
                        cv2.imwrite(snapshot_path, temp_frame)

                        tracker.tracks[pothole_id]["depth_cm"] = depth_cm
                        tracker.tracks[pothole_id]["area_m2"] = area_m2
                        tracker.tracks[pothole_id]["cost"] = cost
                        tracker.tracks[pothole_id]["snapshot_path"] = snapshot_path

                        unique_costed_ids.add(pothole_id)
                        unique_pothole_costs[pothole_id] = cost

                        total_unique_potholes = len(unique_pothole_costs)
                        total_repair_cost = round(sum(unique_pothole_costs.values()), 2)

                        detected_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                        db_data = (
                            detected_time,
                            video_path,
                            frame_number,
                            pothole_id,
                            confidence,
                            x1,
                            y1,
                            x2,
                            y2,
                            depth_cm,
                            area_m2,
                            cost,
                            latitude,
                            longitude,
                            city,
                            region_name,
                            country_name,
                            snapshot_path
                        )

                        insert_record(db_data)

                        csv_row = [
                            detected_time,
                            video_path,
                            frame_number,
                            pothole_id,
                            confidence,
                            depth_cm,
                            area_m2,
                            cost,
                            latitude,
                            longitude,
                            city,
                            region_name,
                            country_name,
                            snapshot_path
                        ]

                        append_csv_row(csv_row)

                        batch_records.append({
                            "pothole_id": pothole_id,
                            "frame_number": frame_number,
                            "confidence": confidence,
                            "depth_cm": depth_cm,
                            "area_m2": area_m2,
                            "cost": cost,
                            "snapshot_path": snapshot_path
                        })

                    depth_cm = tracker.tracks[pothole_id]["depth_cm"]
                    area_m2 = tracker.tracks[pothole_id]["area_m2"]
                    cost = tracker.tracks[pothole_id]["cost"]

                    frame = draw_pothole_box(
                        frame,
                        x1, y1, x2, y2,
                        pothole_id,
                        confidence,
                        depth_cm,
                        area_m2,
                        cost
                    )

                    last_pothole_id = pothole_id
                    last_depth = f"{depth_cm} cm"
                    last_area = f"{area_m2} m2"
                    last_cost = f"Rs. {cost}"

            tracker.remove_old_tracks(frame_number)

            total_repair_cost = round(sum(unique_pothole_costs.values()), 2)

            # ---------------------------------------------------------
            # SEND MAIL EVERY 20 FRAMES
            # ---------------------------------------------------------
            if frame_number % SEND_EMAIL_EVERY_N_FRAMES == 0:
                if EMAIL_ENABLED and len(batch_records) > 0:
                    set_status(
                        f"📧 Sending 20-frame batch email: {batch_start_frame} to {frame_number}",
                        "#ffff00"
                    )

                    sent = send_batch_email_alert(
                        batch_records,
                        batch_start_frame,
                        frame_number,
                        total_unique_potholes,
                        total_repair_cost,
                        latitude,
                        longitude,
                        city,
                        region_name,
                        country_name
                    )

                    if sent:
                        email_success_count += 1
                    else:
                        email_failed_count += 1

                    update_detail(email_sent_value, email_success_count)
                    update_detail(email_failed_value, email_failed_count)

                batch_records = []
                batch_start_frame = frame_number + 1

            cv2.rectangle(frame, (10, 10), (920, 128), (0, 0, 0), -1)

            cv2.putText(
                frame,
                "Road Pothole Detection with 20 Frame Email Alert",
                (25, 42),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.72,
                (0, 255, 255),
                2
            )

            cv2.putText(
                frame,
                f"Frame: {frame_number} | Current: {current_frame_detections} | Unique Potholes: {total_unique_potholes}",
                (25, 78),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (255, 255, 255),
                2
            )

            cv2.putText(
                frame,
                f"Location: {city}, {region_name}, {country_name} | Total Cost: Rs.{total_repair_cost}",
                (25, 112),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.58,
                (0, 255, 0),
                2
            )

            writer.write(frame)

            root.after(0, update_preview, frame.copy())

            update_detail(frame_value, frame_number)
            update_detail(current_detection_value, current_frame_detections)
            update_detail(unique_pothole_value, total_unique_potholes)
            update_detail(total_cost_value, f"Rs. {total_repair_cost}")
            update_detail(last_id_value, last_pothole_id)
            update_detail(last_depth_value, last_depth)
            update_detail(last_area_value, last_area)
            update_detail(last_cost_value, last_cost)

            if total_frames > 0:
                progress_value = int((frame_number / total_frames) * 100)
                update_progress(progress_value)

        # ---------------------------------------------------------
        # SEND REMAINING BATCH MAIL AFTER VIDEO COMPLETE
        # ---------------------------------------------------------
        total_repair_cost = round(sum(unique_pothole_costs.values()), 2)

        if EMAIL_ENABLED and len(batch_records) > 0:
            set_status("📧 Sending remaining batch email after video complete...", "#ffff00")

            sent = send_batch_email_alert(
                batch_records,
                batch_start_frame,
                frame_number,
                total_unique_potholes,
                total_repair_cost,
                latitude,
                longitude,
                city,
                region_name,
                country_name
            )

            if sent:
                email_success_count += 1
            else:
                email_failed_count += 1

            update_detail(email_sent_value, email_success_count)
            update_detail(email_failed_value, email_failed_count)

        cap.release()
        writer.release()

        # ---------------------------------------------------------
        # SAVE TEXT SUMMARY REPORT
        # ---------------------------------------------------------
        with open(TXT_REPORT_PATH, "w", encoding="utf-8") as file:
            file.write("ROAD POTHOLE DETECTION SUMMARY REPORT\n")
            file.write("=" * 60 + "\n")
            file.write(f"Input Video: {video_path}\n")
            file.write(f"Output Marked Video: {OUTPUT_VIDEO_PATH}\n")
            file.write(f"CSV Report: {CSV_REPORT_PATH}\n")
            file.write(f"Database File: {DB_PATH}\n")
            file.write(f"Captured Images Folder: {SNAPSHOT_DIR}\n")
            file.write(f"Extracted Frames Folder: {FRAME_DIR}\n")
            file.write(f"Total Frames Processed: {frame_number}\n")
            file.write(f"Total Unique Potholes Detected: {total_unique_potholes}\n")
            file.write(f"Total Estimated Repair Cost: Rs. {total_repair_cost}\n")
            file.write(f"20-Frame Batch Email Success Count: {email_success_count}\n")
            file.write(f"20-Frame Batch Email Failed Count: {email_failed_count}\n")
            file.write(f"Email Rule: Email sent after every {SEND_EMAIL_EVERY_N_FRAMES} frames if potholes are detected.\n")
            file.write("Final Email Rule: Final summary mail sent after complete video processing.\n")
            file.write(f"Latitude: {latitude}\n")
            file.write(f"Longitude: {longitude}\n")
            file.write(f"City: {city}\n")
            file.write(f"Region: {region_name}\n")
            file.write(f"Country: {country_name}\n")
            file.write("\nCorrected Total Cost Logic:\n")
            file.write("1. YOLO detects pothole bounding boxes.\n")
            file.write("2. Tracker assigns unique pothole ID.\n")
            file.write("3. Depth, area and cost are calculated only once per unique pothole ID.\n")
            file.write("4. Total cost is sum of unique pothole ID costs only.\n")
            file.write("5. Same pothole appearing in multiple frames is not added again.\n")
            file.write("6. Batch email is sent after every 20 frames.\n")
            file.write("7. Final summary email is sent after complete video processing.\n")

        # ---------------------------------------------------------
        # SEND FINAL SUMMARY MAIL AFTER FULL VIDEO COMPLETE
        # ---------------------------------------------------------
        if EMAIL_ENABLED:
            set_status("📧 Sending final summary mail after complete video...", "#ffff00")

            final_sent = send_final_summary_email(
                frame_number,
                total_unique_potholes,
                total_repair_cost,
                email_success_count,
                email_failed_count,
                latitude,
                longitude,
                city,
                region_name,
                country_name
            )

            if final_sent:
                final_email_sent = 1
            else:
                final_email_failed = 1

            update_detail(final_email_value, final_email_sent)
            update_detail(final_email_failed_value, final_email_failed)

        set_status(
            f"✅ Completed! Unique Potholes: {total_unique_potholes} | Cost: Rs.{total_repair_cost}",
            "#00ffcc"
        )

        root.after(0, lambda: messagebox.showinfo(
            "Completed",
            f"Detection Completed Successfully!\n\n"
            f"Unique Potholes: {total_unique_potholes}\n"
            f"Total Repair Cost: Rs. {total_repair_cost}\n"
            f"20-Frame Batch Email Sent: {email_success_count}\n"
            f"20-Frame Batch Email Failed: {email_failed_count}\n"
            f"Final Summary Email Sent: {final_email_sent}\n"
            f"Final Summary Email Failed: {final_email_failed}\n\n"
            f"Marked Video:\n{OUTPUT_VIDEO_PATH}\n\n"
            f"CSV Report:\n{CSV_REPORT_PATH}\n\n"
            f"Database:\n{DB_PATH}"
        ))

    except Exception as e:
        set_status(f"❌ Error: {str(e)}", "#ff4d4d")
        root.after(0, lambda err=str(e): messagebox.showerror("Error", err))

    finally:
        enable_button()


# =========================================================
# SELECT VIDEO
# =========================================================

def detect_potholes():
    video_path = filedialog.askopenfilename(
        title="Select Road Video File",
        filetypes=[
            ("Video Files", "*.mp4 *.avi *.mov *.mkv"),
            ("MP4 Files", "*.mp4"),
            ("All Files", "*.*")]
    )

    if not video_path:
        set_status("❌ No video selected!", "#ff4d4d")
        return

    if EMAIL_ENABLED and not is_email_ready():
        messagebox.showwarning(
            "Email Configuration Missing",
            "Please paste your new Gmail App Password in SENDER_APP_PASSWORD variable.\n\n"
            "Detection will not start until static mail configuration is completed."
        )
        return

    disable_button()
    update_progress(0)

    thread = threading.Thread(target=process_video, args=(video_path,))
    thread.daemon = True
    thread.start()


# =========================================================
# GUI DESIGN - 1400 x 800 RESPONSIVE
# =========================================================

root = tk.Tk()
root.title("Road Pothole Detection Dashboard")
root.geometry("1400x800")
root.minsize(1200, 700)
root.configure(bg="#020617")

root.grid_rowconfigure(1, weight=1)
root.grid_columnconfigure(0, weight=1)

# ---------------- HEADER ---------------- #

header = tk.Frame(root, bg="#020617", height=78)
header.grid(row=0, column=0, sticky="ew")
header.grid_propagate(False)

title_label = tk.Label(
    header,
    text="ROAD POTHOLE DETECTION SYSTEM",
    bg="#020617",
    fg="#ffffff",
    font=("Segoe UI", 26, "bold")
)
title_label.pack(pady=(10, 0))

subtitle_label = tk.Label(
    header,
    text="YOLOv8 Detection | Unique ID Tracking | Depth | Location | Cost",
    bg="#020617",
    fg="#00ffff",
    font=("Segoe UI", 12, "bold")
)
subtitle_label.pack()

# ---------------- MAIN AREA ---------------- #

main_container = tk.Frame(root, bg="#020617")
main_container.grid(row=1, column=0, sticky="nsew", padx=14, pady=8)

main_container.grid_rowconfigure(0, weight=1)
main_container.grid_columnconfigure(0, weight=0)
main_container.grid_columnconfigure(1, weight=1)

left_panel = tk.Frame(main_container, bg="#111827", bd=2, relief="ridge", width=410)
left_panel.grid(row=0, column=0, sticky="ns", padx=(0, 10))
left_panel.grid_propagate(False)

right_panel = tk.Frame(main_container, bg="#111827", bd=2, relief="ridge")
right_panel.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

left_panel.grid_rowconfigure(2, weight=1)
left_panel.grid_columnconfigure(0, weight=1)

# ---------------- LEFT FIXED TOP ---------------- #

left_title = tk.Label(
    left_panel,
    text="Detection Details",
    bg="#111827",
    fg="#00ffff",
    font=("Segoe UI", 17, "bold")
)
left_title.grid(row=0, column=0, pady=(12, 4), sticky="ew")

status_label = tk.Label(
    left_panel,
    text="⚡ System Ready",
    bg="#111827",
    fg="#00ffcc",
    wraplength=370,
    font=("Segoe UI", 10, "bold")
)
status_label.grid(row=1, column=0, pady=(0, 5), sticky="ew")

progress = ttk.Progressbar(
    left_panel,
    orient="horizontal",
    length=360,
    mode="determinate"
)
progress.grid(row=1, column=0, pady=(45, 0), sticky="ew", padx=20)

# ---------------- SCROLLABLE DETAIL AREA ---------------- #

scroll_container = tk.Frame(left_panel, bg="#111827")
scroll_container.grid(row=2, column=0, sticky="nsew", padx=0, pady=(12, 0))

scroll_canvas = tk.Canvas(scroll_container, bg="#111827", highlightthickness=0)
scrollbar = ttk.Scrollbar(scroll_container, orient="vertical", command=scroll_canvas.yview)

detail_frame = tk.Frame(scroll_canvas, bg="#111827")

detail_frame.bind(
    "<Configure>",
    lambda e: scroll_canvas.configure(scrollregion=scroll_canvas.bbox("all"))
)

scroll_canvas.create_window((0, 0), window=detail_frame, anchor="nw", width=380)
scroll_canvas.configure(yscrollcommand=scrollbar.set)

scroll_canvas.pack(side="left", fill="both", expand=True)
scrollbar.pack(side="right", fill="y")


def make_heading(text):
    label = tk.Label(
        detail_frame,
        text=text,
        bg="#111827",
        fg="#22d3ee",
        font=("Segoe UI", 12, "bold")
    )
    label.pack(anchor="w", padx=16, pady=(12, 5))


def make_detail_row(label_text, value_text="-"):
    row = tk.Frame(detail_frame, bg="#111827")
    row.pack(fill="x", padx=16, pady=4)

    label = tk.Label(
        row,
        text=label_text,
        bg="#111827",
        fg="#cbd5e1",
        font=("Segoe UI", 9, "bold"),
        width=16,
        anchor="w"
    )
    label.pack(side="left")

    value = tk.Label(
        row,
        text=value_text,
        bg="#111827",
        fg="#ffffff",
        font=("Segoe UI", 9, "bold"),
        anchor="w",
        wraplength=190
    )
    value.pack(side="left", fill="x", expand=True)

    return value


make_heading("📍 Location Details")
latitude_value = make_detail_row("Latitude:", "Fetching...")
longitude_value = make_detail_row("Longitude:", "Fetching...")
city_value = make_detail_row("City:", "Fetching...")
region_value = make_detail_row("Region:", "Fetching...")
country_value = make_detail_row("Country:", "Fetching...")

make_heading("🕳️ Pothole Detection")
frame_value = make_detail_row("Frame No:", "-")
current_detection_value = make_detail_row("Current Detect:", "-")
unique_pothole_value = make_detail_row("Unique Potholes:", "-")
total_cost_value = make_detail_row("Total Cost:", "-")

make_heading("📌 Last Pothole Info")
last_id_value = make_detail_row("Pothole ID:", "-")
last_depth_value = make_detail_row("Depth:", "-")
last_area_value = make_detail_row("Area:", "-")
last_cost_value = make_detail_row("Repair Cost:", "-")

make_heading("📧 Email Alert Status")
email_sent_value = make_detail_row("Batch Mail Sent:", "0")
email_failed_value = make_detail_row("Batch Mail Failed:", "0")
final_email_value = make_detail_row("Final Mail Sent:", "0")
final_email_failed_value = make_detail_row("Final Mail Failed:", "0")
email_rule_value = make_detail_row("Email Rule:", "Every 20 frames + final mail")

# ---------------- LEFT FIXED BOTTOM BUTTON AREA ---------------- #

action_frame = tk.Frame(left_panel, bg="#0f172a", height=95)
action_frame.grid(row=3, column=0, sticky="ew")
action_frame.grid_propagate(False)

action_frame.grid_columnconfigure(0, weight=1)
action_frame.grid_columnconfigure(1, weight=1)

refresh_location_btn = tk.Button(
    action_frame,
    text="📍 LOCATION",
    command=refresh_location,
    bg="#334155",
    fg="#ffffff",
    activebackground="#475569",
    bd=0,
    cursor="hand2",
    font=("Segoe UI", 10, "bold")
)
refresh_location_btn.grid(row=0, column=0, padx=10, pady=(12, 6), sticky="ew", ipady=8)

run_btn = tk.Button(
    action_frame,
    text="▶ SELECT VIDEO AND RUN",
    command=detect_potholes,
    font=("Segoe UI", 10, "bold"),
    bg="#00ffff",
    fg="#000000",
    activebackground="#00cccc",
    bd=0,
    cursor="hand2"
)
run_btn.grid(row=0, column=1, padx=10, pady=(12, 6), sticky="ew", ipady=8)

note_label = tk.Label(
    action_frame,
    text="Static mail enabled | Total cost = unique pothole ID cost sum only",
    bg="#0f172a",
    fg="#94a3b8",
    font=("Segoe UI", 8, "bold")
)
note_label.grid(row=1, column=0, columnspan=2, pady=(0, 4))

# ---------------- RIGHT VIDEO PANEL ---------------- #

right_panel.grid_rowconfigure(1, weight=1)
right_panel.grid_columnconfigure(0, weight=1)

right_title = tk.Label(
    right_panel,
    text="Live Detection Video Preview",
    bg="#111827",
    fg="#00ffff",
    font=("Segoe UI", 18, "bold")
)
right_title.grid(row=0, column=0, pady=(12, 8), sticky="ew")

video_frame = tk.Frame(right_panel, bg="#000000", bd=3, relief="ridge")
video_frame.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 18))

video_frame.grid_rowconfigure(0, weight=1)
video_frame.grid_columnconfigure(0, weight=1)

video_label = tk.Label(
    video_frame,
    text="Select a road video to start pothole detection",
    bg="#000000",
    fg="#ffffff",
    font=("Segoe UI", 16, "bold")
)
video_label.grid(row=0, column=0, sticky="nsew")

# ---------------- FOOTER ---------------- #

footer = tk.Label(
    root,
    text="© 2026 AI Road Safety System | Pothole Detection System",
    bg="#020617",
    fg="#ffffff",
    font=("Segoe UI", 9, "bold")
)
footer.grid(row=2, column=0, sticky="ew", pady=(0, 4))

refresh_location()

root.mainloop()