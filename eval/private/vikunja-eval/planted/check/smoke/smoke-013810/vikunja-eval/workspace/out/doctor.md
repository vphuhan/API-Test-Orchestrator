# Doctor

ỔN: kiểm tiếp được

- base URL: http://bench-target:8000; spec: 96 path
- service trả lời: 401 ở GET /api/v1/user (không xác thực)
- không xác thực bị chặn: test `deny` theo xác thực có ý nghĩa
- tài khoản alice (owner of projects Home, Work, Private; admin of team Family): 200 ở GET /api/v1/user
- tài khoản bob (member of team Family (read-write on Home); owner of Bob Garage): 200 ở GET /api/v1/user
- tài khoản carol (read-only share on Work): 200 ở GET /api/v1/user
- tài khoản dave (no shares): 200 ở GET /api/v1/user
