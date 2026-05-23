from flask import Flask, render_template, Response, request, jsonify, send_from_directory
import cv2
import os
import tempfile
import json
from roboflow import Roboflow
from datetime import datetime
import subprocess
import threading

app = Flask(__name__)
camera = None

# Load Roboflow Model
rf = Roboflow(api_key="wJ1fsbuwkV2HbLua5I1I")
project = rf.workspace("piea").project("pineapple-mw6zx-c8uwy")
model = project.version(1).model

# Class Colors
class_colors = {
    "Un-Ripe": (0, 255, 255),
    "Semi-Ripe": (0, 165, 255),
    "Ripe": (0, 255, 0)
}

DATA_FILE = "data_log.json"

def load_data():
    if not os.path.exists(DATA_FILE):
        return []
    with open(DATA_FILE, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []

def save_data(entry):
    data = load_data()
    data.append(entry)
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=4)

def gen_frames():
    global camera
    while camera is not None:
        success, frame = camera.read()
        if not success:
            break

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as temp_file:
            cv2.imwrite(temp_file.name, frame)
            temp_path = temp_file.name

        predictions = model.predict(temp_path, confidence=0.4, overlap=0.3).json()
        os.unlink(temp_path)

        counts = {cls: 0 for cls in class_colors}
        for pred in predictions['predictions']:
            class_name = pred["class"]
            if class_name not in class_colors:
                continue
            counts[class_name] += 1
            x, y, w, h = int(pred["x"]), int(pred["y"]), int(pred["width"]), int(pred["height"])
            x1, y1 = int(x - w/2), int(y - h/2)
            x2, y2 = int(x + w/2), int(y + h/2)
            cv2.rectangle(frame, (x1, y1), (x2, y2), class_colors[class_name], 2)
            cv2.putText(frame, f"{class_name} {pred['confidence']:.1%}", (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, class_colors[class_name], 2)

        y_offset = 40
        for cls, count in counts.items():
            cv2.putText(frame, f"{cls}: {count}", (10, y_offset),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, class_colors[cls], 2)
            y_offset += 30

        ret, buffer = cv2.imencode('.jpg', frame)
        frame = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/data')
def data_page():
    data = load_data()[::-1]  # Show latest entries first
    return render_template('data.html', data=data)

@app.route('/PINE/<filename>')
def serve_image(filename):
    return send_from_directory('PINE', filename)

@app.route('/start')
def start():
    global camera
    camera = cv2.VideoCapture(1)
    return 'Camera started'

@app.route('/stop')
def stop():
    global camera
    if camera:
        camera.release()
        camera = None
    return 'Camera stopped'

@app.route('/capture')
def capture():
    global camera
    if not camera:
        return jsonify({"error": "Camera not running"})

    success, frame = camera.read()
    if not success:
        return jsonify({"error": "Capture failed"})

    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as temp_file:
        cv2.imwrite(temp_file.name, frame)
        temp_path = temp_file.name

    predictions = model.predict(temp_path, confidence=0.4, overlap=0.3).json()
    os.unlink(temp_path)

    counts = {cls: 0 for cls in class_colors}
    for pred in predictions['predictions']:
        class_name = pred["class"]
        if class_name not in class_colors:
            continue
        counts[class_name] += 1
        x, y, w, h = int(pred["x"]), int(pred["y"]), int(pred["width"]), int(pred["height"])
        x1, y1 = int(x - w/2), int(y - h/2)
        x2, y2 = int(x + w/2), int(y + h/2)
        cv2.rectangle(frame, (x1, y1), (x2, y2), class_colors[class_name], 2)
        cv2.putText(frame, f"{class_name} {pred['confidence']:.1%}", (x1, y1 - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, class_colors[class_name], 2)

    folder = "PINE"
    os.makedirs(folder, exist_ok=True)
    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    path = os.path.join(folder, filename)
    cv2.imwrite(path, frame)

    entry = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "time": datetime.now().strftime("%H:%M:%S"),
        "ripe": counts["Ripe"],
        "unripe": counts["Un-Ripe"],
        "semiripe": counts["Semi-Ripe"],
        "total": sum(counts.values()),
        "image": filename
    }
    save_data(entry)

    return jsonify({"filename": filename, "prediction": entry})

@app.route('/video_feed')
def video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/start-python')
def start_python():
    # This will run the Node.js server concurrently with the Flask app.
    node_process = subprocess.Popen(["node", "server.js"])
    return 'Node.js server started'

# Running both servers using threading (Optional, depending on how you want to control both servers).
def start_servers():
    flask_thread = threading.Thread(target=lambda: app.run(debug=True, use_reloader=False))
    flask_thread.start()
    
    node_thread = threading.Thread(target=lambda: subprocess.Popen(["node", "server.js"]))
    node_thread.start()

if __name__ == '__main__':
    start_servers()
