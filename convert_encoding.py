def convert():
    try:
        with open('conflicts.txt', 'r', encoding='utf-16') as f:
            content = f.read()
    except:
        # Try reading as utf-8 or default if not utf-16
        with open('conflicts.txt', 'r') as f:
            content = f.read()
            
    with open('conflicts_utf8.txt', 'w', encoding='utf-8') as f:
        f.write(content)

if __name__ == '__main__':
    convert()
