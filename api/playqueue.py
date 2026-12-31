import logging

from flask import Blueprint, jsonify, request

from tools import music, utils
from tools.player import player
from tools.playqueue import playqueue
from tools.util_classes import Task

player_logger = logging.getLogger('player')

playqueue_bp = Blueprint("playlist", __name__, url_prefix="/api/playqueue")


@playqueue_bp.route("", methods=["GET"])
def get():
    playlist = []
    pos, pq_songs = playqueue.get_playqueue()
    for song in pq_songs:
        playlist.append(
            utils.song_class2dict_samll(song)
        )

    return jsonify({
        "current_index": pos,
        "songs": playlist
    })


@playqueue_bp.route("", methods=["POST"])
def add():
    data = request.get_json()

    if not data or "song_id" not in data or data["song_id"] not in music.songs.keys():
        return jsonify({"error": "Song Not Exists"}), 400

    player_logger.info(f"Add Song to Queue, id = {data["song_id"]}")

    song = music.songs[data["song_id"]]

    utils.put_tasks([Task(playqueue.add, [song])])

    return jsonify({"status": "add success"})


@playqueue_bp.route("/play", methods=["POST"])
def play():
    utils.put_tasks([
        Task(player.stop),
        Task(playqueue.move_pos, [-1]),
        Task(player.next)
    ])

    return jsonify({"status": "play"})


@playqueue_bp.route("/play/<index>", methods=["POST"])
def playfrom(index):
    i = utils.int_check(index)
    
    if i >= len(playqueue) or i < 0:
        return jsonify({"error": "index must be int in range"}), 400

    utils.put_tasks([
        Task(playqueue.set_index, [i]),
        Task(player.replay)
    ])

    return jsonify({"status": "play"})


@playqueue_bp.route("", methods=["DELETE"])
def clear():
    utils.put_tasks([
        Task(playqueue.clear),
        Task(player.stop)
    ])

    return jsonify({"status": "delete"})


@playqueue_bp.route("/<index>", methods=["DELETE"])
def delete(index):
    i = utils.int_check(index)
    if i < 0:
        return jsonify({"error": "index must be int"}), 400

    utils.put_tasks([Task(playqueue.delete, [i])])

    return jsonify({"status": "delete"})
