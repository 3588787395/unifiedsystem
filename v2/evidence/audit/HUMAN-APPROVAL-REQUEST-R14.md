# 人类终审书面审批请求（R14，AI 不代签）

- 事实：`v2/locks/seal.lock.json` 当前未重封，`PENDING-APPROVALS.json` 三张审批单 pending、approvers=[]、无 signer；`lock.py status` exit 1 / LOCK_MISMATCH 12。
- 需人类终审人书面完成：
  1. 审阅三张 pending 审批单的目标与哈希；
  2. 由 ≥2 名互异、非作者的人类审批人签署（写入合法 approver/signer 与目标哈希）；
  3. 人类执行/授权 `python3 -X utf8 v2/tools/lock.py seal` 重封并复核 `lock.py status` exit 0；
  4. 归档签署件与重封后锁文件哈希。
- AI 边界：未执行 seal、未填写/伪造任何审批人、未签名。本文件仅为待人类办理清单。
