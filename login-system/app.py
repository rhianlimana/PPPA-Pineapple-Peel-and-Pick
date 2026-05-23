from flask import Flask, render_template, Response, request, jsonify, send_from_directory, redirect, session
import cv2
import os
import tempfile
import json
from roboflow import Roboflow
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'supersecretkey'  # Required for using session

camera = None

# Load Roboflow Model
rf = Roboflow(api_key="qVOYbSHwGZ8Csqjj1cSC")
project = rf.workspace("pineapple-rtcd3").project("pineapple-mw6zx-fmonx")
model = project.version(1).model

# Class Colors (BGR format to match OpenCV)
class_colors = {
    "Un_Ripe": (0, 252, 199),
    "Semi_Ripe": (255, 34, 134),
    "Ripe": (255, 0, 255)
}

# Display names (optional - cleaner labels)
display_names = {
    "Un_Ripe": "Un-Ripe",
    "Semi_Ripe": "Semi-Ripe",
    "Ripe": "Ripe"
}

DATA_FILE = "data_log.json"

def load_data():
    if not os.path.exists(DATA_FILE):
        return {}
    with open(DATA_FILE, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            print("Error loading data from JSON. Returning empty dictionary.")
            return {}

def save_data(username, entry):
    data = load_data()
    if username not in data:
        data[username] = []
    data[username].append(entry)
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=4)

def gen_frames():
    global camera
    while camera is not None:
        success, frame = camera.read()
        if not success:
            print("Failed to capture frame.")  # Debug log if the frame isn't read properly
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
            cv2.putText(frame, f"{display_names[class_name]} {pred['confidence']:.1%}", (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, class_colors[class_name], 2)

        y_offset = 40
        for cls, count in counts.items():
            cv2.putText(frame, f"{display_names[cls]}: {count}", (10, y_offset),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, class_colors[cls], 2)
            y_offset += 30

        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            print("Failed to encode frame.")  # Debug log if frame encoding fails
            break

        frame = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

# Route to stream video feed
@app.route('/video_feed')
def video_feed():
    return Response(gen_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/')
def index():
    # Accept user email from query param and store in Flask session
    user = request.args.get("user")
    if user:
        session['user'] = user
    else:
        user = session.get("user")

    if not user:
        return redirect("/login")

    return render_template('scanner.html', user=user)

@app.route('/data')
def data_page():
    user = request.args.get("user")
    if user:
        session['user'] = user
    else:
        user = session.get("user")

    if not user:
        return redirect("/login")

    all_data = load_data()

    # Ensure user key is a string and exact match only
    if user not in all_data:
        user_data = []
    else:
        user_data = all_data[user][::-1]

    processed_data = []
    for entry in user_data:
        counts = entry.get("counts", {})
        processed_data.append({
            "date": entry.get("date", ""),
            "time": entry.get("date", "").split(" ")[1] if " " in entry.get("date", "") else "",
            "ripe": counts.get("Ripe", 0),
            "semiripe": counts.get("Semi_Ripe", 0),
            "unripe": counts.get("Un_Ripe", 0),
            "total": sum(counts.values()),
            "image": entry.get("image", "")
        })

    return render_template('data.html', data=processed_data)

@app.route('/PINE/<filename>')
def serve_image(filename):
    return send_from_directory('PINE', filename)

@app.route('/start')
def start():
    global camera
    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        return 'Failed to start camera', 500  # Log error if camera fails to start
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
    user = session.get("user")
    if not user:
        return jsonify({"error": "Missing user"}), 400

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
        cv2.putText(frame, f"{display_names[class_name]} {pred['confidence']:.1%}", (x1, y1 - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, class_colors[class_name], 2)

    folder = "PINE"
    os.makedirs(folder, exist_ok=True)
    filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
    path = os.path.join(folder, filename)
    cv2.imwrite(path, frame)

    entry = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "image": filename,
        "counts": counts
    }

    save_data(user, entry)
    return jsonify(entry)

@app.route('/login')
def login():
    return render_template("login.html")

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect('/login')

if __name__ == '__main__':
    app.run(debug=True)
