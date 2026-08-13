import { ApiProperty } from '@nestjs/swagger';

/**
 * 收支记录响应 VO
 * 追溯：SRS 3.5.1 收支记录
 */
export class TransactionRecordVo {
  @ApiProperty({ description: '记录 ID' })
  id!: number;

  @ApiProperty({ description: '交易金额（元），保留两位小数' })
  amount!: number;

  @ApiProperty({ description: '收支类型：1=收入 2=支出' })
  type!: number;

  @ApiProperty({ description: '分类名称' })
  category!: string;

  @ApiProperty({ description: '交易发生日期' })
  transDate!: string;

  @ApiProperty({ description: '备注，最多200字', nullable: true })
  remark!: string | null;

  @ApiProperty({ description: '创建时间' })
  createTime!: string;

  @ApiProperty({ description: '更新时间' })
  updateTime!: string;
}

/**
 * 月度汇总响应 VO
 * 追溯：SRS 3.5.1 汇总统计
 */
export class SummaryVo {
  @ApiProperty({ description: '统计年份', example: 2026 })
  year = 0;

  @ApiProperty({ description: '统计月份', example: 7 })
  month = 0;

  @ApiProperty({ description: '本月收入合计（元）', example: 52000 })
  income = 0;

  @ApiProperty({ description: '本月支出合计（元）', example: 18300.5 })
  expense = 0;

  @ApiProperty({ description: '本月结余（收入-支出）', example: 33699.5 })
  balance = 0;
}
