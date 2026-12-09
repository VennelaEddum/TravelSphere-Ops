from backend.server import app


def _registered_routes():
    for route in app.routes:
        original_router = getattr(route, "original_router", None)
        if original_router is None:
            if getattr(route, "path", None) is not None:
                yield route.path, route
            continue

        prefix = route.include_context.prefix.rstrip("/")
        for nested_route in original_router.routes:
            nested_path = nested_route.path
            yield f"{prefix}{nested_path}", nested_route


def _matching_routes(path, method):
    return [
        route for registered_path, route in _registered_routes()
        if registered_path == path and method in getattr(route, "methods", set())
    ]


def test_module4_task_routes_are_registered_once():
    expected = {
        ("POST", "/api/v1/workforce/staff"): "create_staff_profile",
        ("GET", "/api/v1/workforce/tasks"): "list_tasks",
        ("POST", "/api/v1/workforce/tasks"): "create_task",
        ("POST", "/api/v1/workforce/tasks/{task_id}/claim"): "claim_task",
        ("PUT", "/api/v1/workforce/tasks/{task_id}"): "update_task",
        ("POST", "/api/v1/workforce/tasks/{task_id}/request-reassignment"): "request_task_reassignment",
        ("POST", "/api/v1/workforce/tasks/send-reminders"): "send_task_deadline_reminders",
    }

    for (method, path), handler_name in expected.items():
        matches = _matching_routes(path, method)
        assert len(matches) == 1
        assert matches[0].endpoint.__module__ == "backend.routes_workforce"
        assert matches[0].endpoint.__name__ == handler_name


def test_legacy_task_urls_are_compatibility_adapters():
    expected = {
        ("GET", "/api/workforce/tasks"): "get_tasks",
        ("POST", "/api/workforce/tasks"): "create_task",
        ("PUT", "/api/workforce/tasks/{task_id}"): "update_task",
    }

    for (method, path), handler_name in expected.items():
        matches = _matching_routes(path, method)
        assert len(matches) == 1
        assert matches[0].endpoint.__module__ == "backend.routes_data"
        assert matches[0].endpoint.__name__ == handler_name


def test_workforce_router_is_not_mounted_with_a_doubled_prefix():
    assert not any(
        getattr(route, "path", "").startswith("/api/v1/api/v1/workforce")
        for route in app.routes
    )
