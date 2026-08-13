import { Injectable } from '@nestjs/common';
import { PrismaService } from '@/common/prisma.service';
import { BaseService } from '@/common/crud';

/**
 * 收支记录服务
 *
 * 继承 BaseService 复用通用 CRUD（page/list/info/add/update/delete），
 * 自定义月度汇总聚合查询。
 */
@Injectable()
export class TransactionRecordService extends BaseService {
  constructor(protected prisma: PrismaService) {
    super(prisma, 'transactionRecord');
  }

  /**
   * 月度汇总统计：按收入/支出类型分组聚合指定月份的金额总和
   * @param year 统计年份
   * @param month 统计月份（1-12）
   * @returns { year, month, income, expense, balance }
   */
  async summary(year: number, month: number) {
    // 构造当月日期范围：月初 00:00:00 ~ 次月 00:00:00
    const startDate = new Date(year, month - 1, 1);
    const endDate = new Date(year, month, 1);

    // groupBy type 聚合 amount 求和（Prisma 参数化查询，无 SQL 拼接）
    const rows = await this.prisma.transactionRecord.groupBy({
      by: ['type'],
      where: {
        transDate: {
          gte: startDate,
          lt: endDate,
        },
      },
      _sum: { amount: true },
    });

    // 从聚合结果中提取收入与支出
    let income = 0;
    let expense = 0;
    for (const row of rows) {
      const sum = Number(row._sum.amount) || 0;
      if (row.type === 1) income = sum;
      else if (row.type === 2) expense = sum;
    }

    return {
      year,
      month,
      income,
      expense,
      balance: income - expense,
    };
  }
}
