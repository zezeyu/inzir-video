// 本地接口契约版本。新增桌面端依赖的接口时同步递增。
const API_CONTRACT_VERSION = 3;

function isCompatibleHealth(body) {
  return body?.code === 0
    && body?.data?.status === "ok"
    && body?.data?.contract_version === API_CONTRACT_VERSION;
}

module.exports = { API_CONTRACT_VERSION, isCompatibleHealth };
