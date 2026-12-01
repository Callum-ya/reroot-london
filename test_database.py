from database import get_feedback

feedback = get_feedback()

for row in feedback:
    print(dict(row))