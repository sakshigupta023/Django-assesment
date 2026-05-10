from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .route_service import plan_route


class RoutePlannerView(APIView):
    """
    POST /api/route/
    Body: { "start": "New York, NY", "finish": "Los Angeles, CA" }
    Returns optimal fuel stops and total cost.
    """

    def post(self, request):
        start = request.data.get('start', '').strip()
        finish = request.data.get('finish', '').strip()

        if not start or not finish:
            return Response(
                {"error": "Both 'start' and 'finish' are required."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if start.lower() == finish.lower():
            return Response(
                {"error": "'start' and 'finish' cannot be the same location."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            result = plan_route(start, finish)
            return Response(result, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response(
                {"error": f"An unexpected error occurred: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    def get(self, request):
        """Health check and usage info."""
        return Response({
            "message": "Fuel Route Planner API",
            "usage": {
                "method": "POST",
                "endpoint": "/api/route/",
                "body": {
                    "start": "New York, NY",
                    "finish": "Los Angeles, CA"
                }
            },
            "vehicle_specs": {
                "max_range_miles": 500,
                "fuel_efficiency_mpg": 10
            }
        })
