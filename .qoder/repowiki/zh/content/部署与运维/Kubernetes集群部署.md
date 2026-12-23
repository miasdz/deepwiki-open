# Kubernetes集群部署

<cite>
**本文引用的文件**   
- [Chart.yaml](file://charts/deepwiki-open/Chart.yaml)
- [values.yaml](file://charts/deepwiki-open/values.yaml)
- [deployment.yaml](file://charts/deepwiki-open/templates/deployment.yaml)
- [service.yaml](file://charts/deepwiki-open/templates/service.yaml)
- [configmap.yaml](file://charts/deepwiki-open/templates/configmap.yaml)
- [secret.yaml](file://charts/deepwiki-open/templates/secret.yaml)
- [ingress.yaml](file://charts/deepwiki-open/templates/ingress.yaml)
- [httproute.yaml](file://charts/deepwiki-open/templates/httproute.yaml)
- [pvc.yaml](file://charts/deepwiki-open/templates/pvc.yaml)
- [serviceaccount.yaml](file://charts/deepwiki-open/templates/serviceaccount.yaml)
- [README.md](file://charts/deepwiki-open/README.md)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构总览](#架构总览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能与扩缩容](#性能与扩缩容)
8. [故障恢复与回滚](#故障恢复与回滚)
9. [排错指南](#排错指南)
10. [结论](#结论)

## 简介
本文件面向在Kubernetes上通过Helm部署DeepWiki-Open的工程师与运维人员，系统化说明Chart结构、资源配置、网络暴露、持久化、健康检查、版本升级与回滚策略，以及资源限制、扩缩容和故障恢复方案。该Chart将Python API（端口8001）与Next.js前端（端口3000）打包在同一容器内，默认单副本运行，并通过PVC持久化仓库克隆、嵌入向量与Wiki缓存。

## 项目结构
Helm Chart位于 charts/deepwiki-open，包含：
- Chart元数据：Chart.yaml
- 参数化配置：values.yaml
- 模板文件：templates/*.yaml（Deployment、Service、ConfigMap、Secret、Ingress、HTTPRoute、PVC、ServiceAccount等）
- 文档与测试：README.md、tests/

```mermaid
graph TB
A["Chart.yaml"] --> B["values.yaml"]
B --> C["templates/deployment.yaml"]
B --> D["templates/service.yaml"]
B --> E["templates/configmap.yaml"]
B --> F["templates/secret.yaml"]
B --> G["templates/ingress.yaml"]
B --> H["templates/httproute.yaml"]
B --> I["templates/pvc.yaml"]
B --> J["templates/serviceaccount.yaml"]
```

**图表来源**
- [Chart.yaml:1-19](file://charts/deepwiki-open/Chart.yaml#L1-L19)
- [values.yaml:1-197](file://charts/deepwiki-open/values.yaml#L1-L197)
- [deployment.yaml:1-151](file://charts/deepwiki-open/templates/deployment.yaml#L1-L151)
- [service.yaml:1-24](file://charts/deepwiki-open/templates/service.yaml#L1-L24)
- [configmap.yaml:1-13](file://charts/deepwiki-open/templates/configmap.yaml#L1-L13)
- [secret.yaml:1-14](file://charts/deepwiki-open/templates/secret.yaml#L1-L14)
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)
- [pvc.yaml:1-22](file://charts/deepwiki-open/templates/pvc.yaml#L1-L22)
- [serviceaccount.yaml:1-14](file://charts/deepwiki-open/templates/serviceaccount.yaml#L1-L14)

**章节来源**
- [Chart.yaml:1-19](file://charts/deepwiki-open/Chart.yaml#L1-L19)
- [values.yaml:1-197](file://charts/deepwiki-open/values.yaml#L1-L197)
- [README.md:1-154](file://charts/deepwiki-open/README.md#L1-L154)

## 核心组件
- 应用镜像与容器：单容器同时启动Python API（8001）与Next.js前端（3000），以非root用户运行，根文件系统只读，写路径挂载到卷。
- Deployment：单副本、Recreate策略，挂载scratch空目录与可选PVC数据卷，注入环境变量与探针。
- Service：ClusterIP默认，暴露http(3000)与api(8001)两个端口。
- ConfigMap/Secret：非敏感配置与密钥分别注入为环境变量；支持引用已有Secret。
- Ingress/HTTPRoute：支持传统Ingress或Gateway API HTTPRoute，可将特定前缀路由至API。
- PVC：默认启用，持久化~/.adalflow（仓库、嵌入、缓存）。
- ServiceAccount：可创建独立SA，默认不自动挂载Token。

**章节来源**
- [deployment.yaml:1-151](file://charts/deepwiki-open/templates/deployment.yaml#L1-L151)
- [service.yaml:1-24](file://charts/deepwiki-open/templates/service.yaml#L1-L24)
- [configmap.yaml:1-13](file://charts/deepwiki-open/templates/configmap.yaml#L1-L13)
- [secret.yaml:1-14](file://charts/deepwiki-open/templates/secret.yaml#L1-L14)
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)
- [pvc.yaml:1-22](file://charts/deepwiki-open/templates/pvc.yaml#L1-L22)
- [serviceaccount.yaml:1-14](file://charts/deepwiki-open/templates/serviceaccount.yaml#L1-L14)
- [values.yaml:1-197](file://charts/deepwiki-open/values.yaml#L1-L197)

## 架构总览
下图展示Helm渲染后的主要资源及其交互关系：Deployment承载双进程容器，Service聚合Pod端口，Ingress/HTTPRoute提供外部入口，PVC提供持久存储，ConfigMap/Secret注入配置。

```mermaid
graph TB
subgraph "外部访问"
U["浏览器/客户端"]
end
subgraph "Kubernetes"
I["Ingress"]
R["HTTPRoute(Gateway)"]
S["Service(http:3000, api:8001)"]
D["Deployment(单副本)"]
P["PVC(~/.adalflow)"]
CM["ConfigMap(非敏感配置)"]
SEC["Secret(敏感配置)"]
end
U --> I
U --> R
I --> S
R --> S
S --> D
D --> P
D --> CM
D --> SEC
```

**图表来源**
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)
- [service.yaml:1-24](file://charts/deepwiki-open/templates/service.yaml#L1-L24)
- [deployment.yaml:1-151](file://charts/deepwiki-open/templates/deployment.yaml#L1-L151)
- [pvc.yaml:1-22](file://charts/deepwiki-open/templates/pvc.yaml#L1-L22)
- [configmap.yaml:1-13](file://charts/deepwiki-open/templates/configmap.yaml#L1-L13)
- [secret.yaml:1-14](file://charts/deepwiki-open/templates/secret.yaml#L1-L14)

## 详细组件分析

### Helm Chart元数据与参数化
- Chart.yaml声明应用名、类型、版本、Kubernetes最低版本要求及源码地址。
- values.yaml集中管理镜像、安全上下文、服务、Ingress/HTTPRoute、Secret/ConfigMap、持久化、探针、资源限制、调度策略等全部可调参数。

关键要点
- 镜像：repository/tag/digest、pullPolicy、imagePullSecrets。
- 安全：podSecurityContext与securityContext确保非root、只读根文件系统、能力全降。
- 服务：type、http/api端口、annotations。
- 暴露：ingress.enabled/hosts/apiPaths/tls；httpRoute.parentRefs/hostnames/apiPaths。
- 配置：config（非敏感）、secret.existingSecret或secret.values（敏感）。
- 持久化：enabled/existingClaim/storageClass/accessModes/size/annotations。
- 探针：startup/liveness/readiness，分别探测API健康与前端代理的健康。
- 资源：requests/limits，内存建议按docker-compose对齐。
- 调度：nodeSelector/tolerations/affinity/priorityClassName。

**章节来源**
- [Chart.yaml:1-19](file://charts/deepwiki-open/Chart.yaml#L1-L19)
- [values.yaml:1-197](file://charts/deepwiki-open/values.yaml#L1-L197)

### Deployment与容器生命周期
- 单副本、Recreate策略，避免多副本争用ReadWriteOnce卷。
- 容器暴露http(3000)与api(8001)端口，HOME指向scratch卷，日志与缓存写入临时卷。
- envFrom优先加载ConfigMap与Secret，再叠加env/envFrom自定义项。
- 探针：
  - startup：/health@api，适合慢启动场景。
  - liveness：/health@api，异常时重启。
  - readiness：/api/auth/status@http，需前后端均就绪。
- 卷：
  - scratch：emptyDir，含home/logs/next-cache/embedding-cache/tmp子路径，受sizeLimit保护。
  - data：PVC或emptyDir，用于~/.adalflow。

```mermaid
flowchart TD
Start(["Pod启动"]) --> Env["注入环境变量<br/>ConfigMap/Secret/envFrom"]
Env --> Vols["挂载scratch与data卷"]
Vols --> Probes["执行启动探针"]
Probes --> Ready{"就绪?"}
Ready --> |否| Wait["等待重试"] --> Probes
Ready --> |是| Serve["提供服务(3000/8001)"]
Serve --> Health["定期存活/就绪检查"]
Health --> |失败| Restart["触发重启/摘除流量"]
Health --> |成功| Serve
```

**图表来源**
- [deployment.yaml:1-151](file://charts/deepwiki-open/templates/deployment.yaml#L1-L151)
- [values.yaml:149-178](file://charts/deepwiki-open/values.yaml#L149-L178)

**章节来源**
- [deployment.yaml:1-151](file://charts/deepwiki-open/templates/deployment.yaml#L1-L151)
- [values.yaml:149-178](file://charts/deepwiki-open/values.yaml#L149-L178)

### Service与网络暴露
- Service默认ClusterIP，暴露http(3000)与api(8001)。
- 对外暴露方式：
  - LoadBalancer：直接暴露两端口，便于浏览器直连API进行WebSocket通信。
  - Gateway API HTTPRoute：可同时定义前端与API两条路由，或通过同一Host的不同Listener区分。
  - Ingress：将特定前缀（如/ws、/codemap）转发至api端口，其余至http端口。

```mermaid
sequenceDiagram
participant Client as "浏览器"
participant Ingress as "Ingress/Gateway"
participant SVC as "Service"
participant Pod as "Pod(3000/8001)"
Client->>Ingress : 请求 / (前端)
Ingress->>SVC : 转发到 http(3000)
SVC->>Pod : 转发到 http(3000)
Pod-->>Client : 返回前端页面
Client->>Ingress : 请求 /ws 或 /codemap
Ingress->>SVC : 转发到 api(8001)
SVC->>Pod : 转发到 api(8001)
Pod-->>Client : 返回API/WebSocket响应
```

**图表来源**
- [service.yaml:1-24](file://charts/deepwiki-open/templates/service.yaml#L1-L24)
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)

**章节来源**
- [service.yaml:1-24](file://charts/deepwiki-open/templates/service.yaml#L1-L24)
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)
- [values.yaml:61-107](file://charts/deepwiki-open/values.yaml#L61-L107)

### ConfigMap与Secret管理
- ConfigMap：由values.config生成，键值对作为环境变量注入。
- Secret：
  - secret.existingSecret：优先使用已有Secret，其Key映射为环境变量。
  - secret.values：未指定existingSecret时，由Chart创建Secret并注入。
- 环境变量优先级：envFrom(ConfigMap/Secret)后，再叠加env/envFrom扩展项。

```mermaid
flowchart LR
V["values.config"] --> CM["ConfigMap"]
S["secret.existingSecret 或 secret.values"] --> SEC["Secret"]
CM --> ENV["环境变量注入"]
SEC --> ENV
ENV --> POD["Pod容器环境"]
```

**图表来源**
- [configmap.yaml:1-13](file://charts/deepwiki-open/templates/configmap.yaml#L1-L13)
- [secret.yaml:1-14](file://charts/deepwiki-open/templates/secret.yaml#L1-L14)
- [deployment.yaml:62-83](file://charts/deepwiki-open/templates/deployment.yaml#L62-L83)

**章节来源**
- [configmap.yaml:1-13](file://charts/deepwiki-open/templates/configmap.yaml#L1-L13)
- [secret.yaml:1-14](file://charts/deepwiki-open/templates/secret.yaml#L1-L14)
- [deployment.yaml:62-83](file://charts/deepwiki-open/templates/deployment.yaml#L62-L83)
- [values.yaml:108-121](file://charts/deepwiki-open/values.yaml#L108-L121)

### 持久化存储
- 默认启用PVC，持久化~/.adalflow（仓库、嵌入、缓存）。
- 可通过existingClaim复用现有PVC；storageClass为空时使用集群默认。
- 当禁用持久化时，使用emptyDir，重启后数据丢失。

```mermaid
flowchart TD
Enable{"persistence.enabled?"}
Enable --> |是| UsePVC["使用PVC挂载 ~/.adalflow"]
Enable --> |否| UseEmpty["使用emptyDir(重启丢失)"]
UsePVC --> Data["保留仓库/嵌入/缓存"]
UseEmpty --> NoData["无持久数据"]
```

**图表来源**
- [pvc.yaml:1-22](file://charts/deepwiki-open/templates/pvc.yaml#L1-L22)
- [deployment.yaml:125-135](file://charts/deepwiki-open/templates/deployment.yaml#L125-L135)
- [values.yaml:123-139](file://charts/deepwiki-open/values.yaml#L123-L139)

**章节来源**
- [pvc.yaml:1-22](file://charts/deepwiki-open/templates/pvc.yaml#L1-L22)
- [deployment.yaml:125-135](file://charts/deepwiki-open/templates/deployment.yaml#L125-L135)
- [values.yaml:123-139](file://charts/deepwiki-open/values.yaml#L123-L139)

### Ingress与HTTPRoute路由
- Ingress：
  - enabled控制是否创建。
  - hosts.paths路由到http端口；apiPaths列表路由到api端口。
  - 支持className、annotations、tls。
- HTTPRoute（Gateway API）：
  - parentRefs绑定Gateway监听器。
  - hostnames匹配域名。
  - apiPaths路由到api端口，默认/路由到http端口。
  - 可选第二条HTTPRoute将所有流量路由到api端口（用于WebSocket场景）。

```mermaid
flowchart TD
Host["域名/主机"] --> Rule{"匹配规则"}
Rule --> |apiPaths| API["Service.api(8001)"]
Rule --> |其他| FE["Service.http(3000)"]
```

**图表来源**
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)
- [values.yaml:72-107](file://charts/deepwiki-open/values.yaml#L72-L107)

**章节来源**
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)
- [values.yaml:72-107](file://charts/deepwiki-open/values.yaml#L72-L107)

### 健康检查与探针
- startupProbe：/health@api，periodSeconds=5，failureThreshold=60，适配慢启动。
- livenessProbe：/health@api，periodSeconds=30，timeoutSeconds=10，failureThreshold=3。
- readinessProbe：/api/auth/status@http，periodSeconds=10，timeoutSeconds=5，failureThreshold=3。

```mermaid
stateDiagram-v2
[*] --> Starting
Starting --> Ready : "startupProbe 成功"
Ready --> NotReady : "readinessProbe 失败"
NotReady --> Ready : "readinessProbe 成功"
Ready --> Terminating : "livenessProbe 失败"
Terminating --> [*]
```

**图表来源**
- [deployment.yaml:84-101](file://charts/deepwiki-open/templates/deployment.yaml#L84-L101)
- [values.yaml:149-178](file://charts/deepwiki-open/values.yaml#L149-L178)

**章节来源**
- [deployment.yaml:84-101](file://charts/deepwiki-open/templates/deployment.yaml#L84-L101)
- [values.yaml:149-178](file://charts/deepwiki-open/values.yaml#L149-L178)

### ServiceAccount与安全上下文
- ServiceAccount：可创建独立SA，默认automountServiceAccountToken=false（应用不访问K8s API）。
- podSecurityContext：runAsNonRoot、UID/GID、fsGroup、seccompProfile。
- securityContext：readOnlyRootFilesystem=true、drop ALL capabilities、禁止特权提升。

**章节来源**
- [serviceaccount.yaml:1-14](file://charts/deepwiki-open/templates/serviceaccount.yaml#L1-L14)
- [values.yaml:33-59](file://charts/deepwiki-open/values.yaml#L33-L59)

## 依赖关系分析
- Deployment依赖：
  - Service（selector匹配labels）
  - ConfigMap/Secret（envFrom）
  - PVC（data卷）
  - Scratch emptyDir（多个子路径）
- Ingress/HTTPRoute依赖Service的http与api端口。
- values.yaml驱动所有模板渲染。

```mermaid
graph LR
V["values.yaml"] --> T1["deployment.yaml"]
V --> T2["service.yaml"]
V --> T3["configmap.yaml"]
V --> T4["secret.yaml"]
V --> T5["ingress.yaml"]
V --> T6["httproute.yaml"]
V --> T7["pvc.yaml"]
V --> T8["serviceaccount.yaml"]
T1 --> S["service.yaml"]
T1 --> C["configmap.yaml"]
T1 --> K["secret.yaml"]
T1 --> P["pvc.yaml"]
T5 --> S
T6 --> S
```

**图表来源**
- [values.yaml:1-197](file://charts/deepwiki-open/values.yaml#L1-L197)
- [deployment.yaml:1-151](file://charts/deepwiki-open/templates/deployment.yaml#L1-L151)
- [service.yaml:1-24](file://charts/deepwiki-open/templates/service.yaml#L1-L24)
- [configmap.yaml:1-13](file://charts/deepwiki-open/templates/configmap.yaml#L1-L13)
- [secret.yaml:1-14](file://charts/deepwiki-open/templates/secret.yaml#L1-L14)
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)
- [pvc.yaml:1-22](file://charts/deepwiki-open/templates/pvc.yaml#L1-L22)
- [serviceaccount.yaml:1-14](file://charts/deepwiki-open/templates/serviceaccount.yaml#L1-L14)

**章节来源**
- [values.yaml:1-197](file://charts/deepwiki-open/values.yaml#L1-L197)
- [deployment.yaml:1-151](file://charts/deepwiki-open/templates/deployment.yaml#L1-L151)

## 性能与扩缩容
- 资源限制：
  - requests：cpu=250m，memory=2Gi
  - limits：memory=6Gi
  - 建议根据仓库规模与嵌入任务调整memory limit。
- 扩缩容：
  - 默认replicas=1且strategy=Recreate，因数据卷为ReadWriteOnce且应用维护本地状态。
  - 如需水平扩展，需评估共享存储与状态一致性，必要时引入外部存储或会话外置。
- 终止优雅退出：terminationGracePeriodSeconds=30，给应用时间完成收尾。
- 调度：
  - nodeSelector/tolerations/affinity/priorityClassName可按节点特性与优先级调度。

**章节来源**
- [values.yaml:141-187](file://charts/deepwiki-open/values.yaml#L141-L187)
- [deployment.yaml:10-13](file://charts/deepwiki-open/templates/deployment.yaml#L10-L13)

## 故障恢复与回滚
- 版本回滚：
  - 使用helm rollback回滚到上一可用版本；revisionHistoryLimit控制保留历史版本数。
- 健康检查失效：
  - livenessProbe失败触发Pod重启；readinessProbe失败从Service摘除流量。
- 配置变更：
  - 更新ConfigMap/Secret后，Deployment注解checksum会变化，触发滚动更新。
- 存储问题：
  - PVC绑定失败或容量不足会导致Pod无法调度；检查StorageClass与PVC状态。
- 网络问题：
  - Ingress/HTTPRoute未正确配置可能导致WebSocket连接失败；确保apiPaths或Gateway Listener正确。

**章节来源**
- [values.yaml:19-20](file://charts/deepwiki-open/values.yaml#L19-L20)
- [deployment.yaml:19-25](file://charts/deepwiki-open/templates/deployment.yaml#L19-L25)
- [deployment.yaml:84-101](file://charts/deepwiki-open/templates/deployment.yaml#L84-L101)
- [ingress.yaml:1-48](file://charts/deepwiki-open/templates/ingress.yaml#L1-L48)
- [httproute.yaml:1-69](file://charts/deepwiki-open/templates/httproute.yaml#L1-L69)

## 排错指南
- 安装与验证
  - helm lint校验Chart语法。
  - helm test调用健康端点验证后端与前端代理。
- 常见问题
  - 镜像拉取失败：检查image.repository/tag/digest与imagePullSecrets。
  - 权限问题：确认podSecurityContext与securityContext设置，确保HOME与写路径已挂载。
  - 探针失败：检查/health与/api/auth/status可达性，适当调整period/failureThreshold。
  - 持久化不可用：检查StorageClass、PVC绑定状态与accessModes。
  - WebSocket连接失败：确保浏览器能访问api端口（LoadBalancer或Gateway Listener），或构建镜像时设置NEXT_PUBLIC_WS_BASE_URL并在Ingress/HTTPRoute中配置apiPaths。

**章节来源**
- [README.md:80-86](file://charts/deepwiki-open/README.md#L80-L86)
- [values.yaml:149-178](file://charts/deepwiki-open/values.yaml#L149-L178)
- [values.yaml:108-121](file://charts/deepwiki-open/values.yaml#L108-L121)
- [values.yaml:123-139](file://charts/deepwiki-open/values.yaml#L123-L139)
- [values.yaml:61-107](file://charts/deepwiki-open/values.yaml#L61-L107)

## 结论
该Helm Chart提供了完整的Kubernetes部署能力：安全的容器运行环境、灵活的配置注入、稳定的健康检查、可选的持久化存储、以及多种网络暴露方式。通过合理的资源限制与调度策略，可在生产环境中稳定运行。结合版本回滚与健康检查机制，可实现可靠的升级与故障恢复流程。