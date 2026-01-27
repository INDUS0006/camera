import subprocess

def check_conflicts():
    try:
        # Run git status --porcelain
        result = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True, check=True)
        lines = result.stdout.splitlines()
        conflicts = []
        for line in lines:
            status = line[:2]
            file = line[3:]
            # Check for conflict states: DD, AU, UD, UA, DU, AA, UU
            if status in ['DD', 'AU', 'UD', 'UA', 'DU', 'AA', 'UU']:
                conflicts.append(file)
        
        print("CONFLICTS_START")
        for c in conflicts:
            print(c)
        print("CONFLICTS_END")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_conflicts()
