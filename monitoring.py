from prometheus_client import Counter, Gauge, Histogram, generate_latest
from fastapi import Response
import time

# Metrics
REQUESTS = Counter('http_requests_total', 'Total HTTP requests', ['method', 'endpoint', 'status'])
REQUEST_DURATION = Histogram('http_request_duration_seconds', 'HTTP request duration', ['method', 'endpoint'])
ACTIVE_CONNECTIONS = Gauge('websocket_active_connections', 'Active WebSocket connections')
PRICE_UPDATES = Counter('price_updates_total', 'Total price updates sent')
ERRORS = Counter('errors_total', 'Total errors', ['type'])

@app.middleware("http")
async def monitor_requests(request, call_next):
    start_time = time.time()
    
    try:
        response = await call_next(request)
        duration = time.time() - start_time
        
        REQUEST_DURATION.labels(
            method=request.method,
            endpoint=request.url.path
        ).observe(duration)
        
        REQUESTS.labels(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code
        ).inc()
        
        return response
        
    except Exception as e:
        ERRORS.labels(type=type(e).__name__).inc()
        raise

@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint"""
    # Update active connections gauge
    ACTIVE_CONNECTIONS.set(len(manager.active_connections))
    
    return Response(
        content=generate_latest(),
        media_type="text/plain"
    )

@app.get("/health")
async def health_check():
    """Health check endpoint for monitoring"""
    return {
        "status": "healthy",
        "timestamp": time.time(),
        "version": "4.1",
        "connections": len(manager.active_connections),
        "uptime": time.time() - startup_time
    }