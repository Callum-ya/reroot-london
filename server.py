import os

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash,
    jsonify
)

from math import isfinite
from routing_service import load_network, calculate_routes

from flask_wtf.csrf import CSRFProtect

from database import initialise_database, insert_feedback

app = Flask(
    __name__,
    template_folder="web",
    static_folder="web",
    static_url_path="/static"
)

app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
app.config["TEMPLATES_AUTO_RELOAD"] = True

csrf = CSRFProtect(app)

graph = load_network()

initialise_database()

@app.get("/")
def home():
    return render_template("index.html")

@app.get("/feedback")
def feedback():
    return render_template("feedback.html")

@app.post("/feedback")
def submit_feedback():

    rating = request.form.get("rating", type=int)
    liked = request.form.get("liked", "").strip()
    requested_features = request.form.get("requested_features", "").strip()
    next_area = request.form.get("next_area", "").strip()
    other_feedback = request.form.get("other_feedback", "").strip()

    if rating not in range(1, 6):
        return "Invalid rating.", 400

    if (
        len(liked) > 2000
        or len(requested_features) > 2000
        or len(next_area) > 150
        or len(other_feedback) > 2000
    ):
        return "Feedback exceeds maximum length.", 400

    insert_feedback(
        rating,
        liked,
        requested_features,
        next_area,
        other_feedback
    )

    flash("Thank you! Your feedback has been submitted.", "success")

    return redirect(url_for("feedback"), code=303)


@app.get("/api/routes")
def get_routes():

    start_lat = request.args.get("start_lat", type=float)
    start_lon = request.args.get("start_lon", type=float)
    end_lat = request.args.get("end_lat", type=float)
    end_lon = request.args.get("end_lon", type=float)

    coordinates = [start_lat, start_lon, end_lat, end_lon]

    if any(x is None or not isfinite(x) for x in coordinates):
        return jsonify({
            "error": "Valid coordinates are required."
        }), 400

    if not (
        -90 <= start_lat <= 90
        and -90 <= end_lat <= 90
        and -180 <= start_lon <= 180
        and -180 <= end_lon <= 180
    ):
        return jsonify({
            "error": "Coordinates are out of range."
        }), 400

    start = (start_lat, start_lon)
    end = (end_lat, end_lon)

    try:
        results = calculate_routes(graph, start, end)

    except ValueError as error:
        return jsonify({
            "error": str(error)
        }), 400

    return jsonify(results)

@app.get("/planner")
def planner():
    return render_template("planner.html")

if __name__ == "__main__":
    app.run()