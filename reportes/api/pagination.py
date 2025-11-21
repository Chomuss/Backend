from rest_framework.pagination import LimitOffsetPagination

class SmallResultsSetPagination(LimitOffsetPagination):
    default_limit = 20
    max_limit = 200
