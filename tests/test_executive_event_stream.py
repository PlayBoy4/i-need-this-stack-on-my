import threading
import time

from fusiondesk.core.executive_event_stream import ExecutiveEventStream


def snapshot(events, state="EXECUTING"):
    return {"executive": {"timeline": list(events), "mission_state": state}}


def event(index):
    return {"event_id": f"mission:{index}:step", "timestamp": f"2026-07-16T00:00:0{index}Z", "source_event": "step.completed"}


def test_two_concurrent_clients_receive_same_persisted_events():
    store = [event(1)]
    barrier = threading.Barrier(3)
    results = [[], []]

    def client(slot):
        barrier.wait()
        results[slot] = [frame.event_id for frame in ExecutiveEventStream(lambda: snapshot(store, "COMPLETED"), poll_interval=.01).frames() if frame.event_id]

    threads = [threading.Thread(target=client, args=(index,)) for index in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait()
    for thread in threads:
        thread.join()
    assert results == [["mission:1:step"], ["mission:1:step"]]


def test_disconnect_of_one_generator_does_not_terminate_other():
    stream = ExecutiveEventStream(lambda: snapshot([event(1), event(2)], "COMPLETED"), poll_interval=.01)
    first = stream.frames()
    assert next(first).event_id == "mission:1:step"
    first.close()
    second = [frame.event_id for frame in stream.frames() if frame.event_id]
    assert second == ["mission:1:step", "mission:2:step"]


def test_last_event_id_resumes_after_acknowledged_event():
    frames = list(ExecutiveEventStream(lambda: snapshot([event(1), event(2)], "COMPLETED")).frames(last_event_id="mission:1:step"))
    assert [frame.event_id for frame in frames if frame.event_id] == ["mission:2:step"]


def test_duplicate_events_are_not_emitted_to_one_client():
    frames = list(ExecutiveEventStream(lambda: snapshot([event(1), event(1)], "COMPLETED")).frames())
    assert [frame.event_id for frame in frames if frame.event_id] == ["mission:1:step"]


def test_slow_client_does_not_block_persisted_event_producer():
    store = []
    produced = threading.Event()

    def producer():
        store.append(event(1))
        produced.set()

    generator = ExecutiveEventStream(lambda: snapshot(store, "EXECUTING"), poll_interval=.01, heartbeat_interval=.02, maximum_seconds=.08).frames()
    thread = threading.Thread(target=producer)
    thread.start()
    assert produced.wait(.2)
    time.sleep(.03)
    assert next(generator).event_id == "mission:1:step"
    thread.join()


def test_heartbeat_is_connection_metadata_not_mission_event():
    stream = ExecutiveEventStream(lambda: snapshot([], "EXECUTING"), poll_interval=.01, heartbeat_interval=.02, maximum_seconds=.03)
    frames = list(stream.frames())
    heartbeat = next(frame for frame in frames if frame.event == "executive.heartbeat")
    assert heartbeat.event_id is None
    assert heartbeat.data["source"] == "persisted-executive-view"


def test_every_persisted_timeline_event_is_emitted_before_terminal_snapshot():
    events = [event(index) for index in range(1, 126)]

    frames = list(ExecutiveEventStream(lambda: snapshot(events, "COMPLETED")).frames())

    emitted = [frame for frame in frames if frame.event == "executive.event"]
    assert [frame.event_id for frame in emitted] == [item["event_id"] for item in events]
    assert frames[-1].event == "executive.snapshot"
