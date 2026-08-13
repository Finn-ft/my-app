import { Module } from '@nestjs/common';
import { TransactionRecordController } from './controllers/admin/transaction-record.controller';
import { TransactionRecordService } from './services/transaction-record.service';

/**
 * 记账模块
 *
 * 聚合收支记录（TransactionRecord）的控制器与服务，
 * 当前为独立功能模块，不依赖其他业务模块。
 * 追溯：SRS 3.1 总体功能架构 — 财务管理
 */
@Module({
  controllers: [TransactionRecordController],
  providers: [TransactionRecordService],
  exports: [TransactionRecordService],
})
export class FinanceModule {}
