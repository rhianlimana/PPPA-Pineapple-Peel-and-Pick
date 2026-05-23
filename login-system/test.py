from roboflow import Roboflow

print("Loading Roboflow workspace...")

# Use your new API key
rf = Roboflow(api_key="qVOYbSHwGZ8Csqjj1cSC")

try:
    workspace = rf.workspace("pineapple-rtcd3")
    projects = workspace.projects()
    print("API key is valid. Projects in workspace:")
    
    for project in projects:
        print(f"- {project}")  # Don't use .name — project is a string
except Exception as e:
    print("Failed to access workspace or projects.")
    print("Error:", e)
