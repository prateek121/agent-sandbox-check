# Keep existing keys only. Constructing {CapAdd} would turn a missing key into null.
def keep($keys):
  with_entries(select(.key as $key | $keys | index($key)));

if type != "array" then error("Expected an inspect array") else
  map(
    keep(["Config", "HostConfig", "Mounts"]) |
    .Config |= keep(["User"]) |
    .HostConfig |= keep(["Privileged", "ReadonlyRootfs", "NetworkMode",
                         "CapAdd", "CapDrop", "PidMode", "IpcMode"]) |
    .Mounts |= (if type == "array" then map(keep(["Type", "RW"]))
                else error("Expected a mounts array") end)
  )
end
