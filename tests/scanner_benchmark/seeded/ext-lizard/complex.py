def classify(value):
    if value > 10:
        return "large"
    if value > 5:
        return "medium"
    if value > 0:
        return "small"
    return "other"
