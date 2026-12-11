import urllib.request, json

url = 'http://localhost:3080/v2/projects'
req = urllib.request.Request(url, headers={'Accept': 'application/json'})

try:
    with urllib.request.urlopen(req, timeout=5) as r:
        projects = json.load(r)
        if projects:
            project = projects[0]
            project_id = project['project_id']
            print(f"Project: {project['name']} ({project_id})")
            print()

            nodes_url = f"http://localhost:3080/v2/projects/{project_id}/nodes"
            nodes_req = urllib.request.Request(nodes_url, headers={'Accept': 'application/json'})
            with urllib.request.urlopen(nodes_req, timeout=5) as nr:
                nodes = json.load(nr)
                print(f"Total nodes: {len(nodes)}\n")

                for i, node in enumerate(nodes[:5]):
                    print(f"Node {i+1}:")
                    print(f"  name: {node.get('name')}")
                    print(f"  node_type: {node.get('node_type')}")
                    print(f"  node_model: {node.get('node_model')}")
                    print(f"  console_host: {node.get('console_host')}")
                    print(f"  console_port: {node.get('console_port')}")
                    print(f"  status: {node.get('status')}")
                    props = node.get('properties', {})
                    if isinstance(props, dict):
                        print(f"  properties keys: {list(props.keys())[:5]}")
                    print()
except Exception as e:
    print(f"Error: {type(e).__name__}: {e}")
