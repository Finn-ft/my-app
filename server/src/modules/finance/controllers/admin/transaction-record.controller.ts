import { Get, Query, Post, Put, Body } from '@nestjs/common';
import { ApiTags, ApiOperation, ApiQuery, ApiBody } from '@nestjs/swagger';
import { CrudController, CrudControllerFactory } from '@/common/crud';
import { PageOptions } from '@/common/crud/base.service';
import { ApiResult, ApiPageResult } from '@/common/decorators';
import { Perms } from '@/common/decorators/perms.decorator';
import { TransactionRecordService } from '../../services/transaction-record.service';
import { TransactionRecordVo, SummaryVo } from '../../vo/transaction-record.vo';
import { SummaryQueryDto, CreateTransactionRecordDto, UpdateTransactionRecordDto } from '../../dto/transaction-record.dto';

/**
 * 收支记录控制器
 *
 * 通过 CrudController 自动生成标准 CRUD 路由，额外提供月度汇总自定义接口。
 * 重写 add/update 方法以注入 DTO 校验（基类 body 为 any，无校验）。
 * 数据隔离说明：本系统为个人单用户使用（SRS 2.5 "用户：系统唯一使用人"），
 * 因此 TransactionRecord 表不设 userId 字段，所有数据归属当前登录用户。
 *
 * 追溯：SRS 3.5.1 收支记录 + LLD 5.2 接口清单
 */
@ApiTags('收支记录')
@CrudController({
  prefix: 'admin/finance/record',
  api: ['add', 'delete', 'update', 'info', 'list', 'page'],
  pageQueryOp: {
    keyWordLikeFields: ['category', 'remark'],
    fieldEq: ['type', 'category'],
    addOrderBy: { transDate: 'desc' },
  },
})
export class TransactionRecordController extends CrudControllerFactory(TransactionRecordVo) {
  constructor(private readonly transactionRecordService: TransactionRecordService) {
    super(transactionRecordService);
  }

  /**
   * 覆写基类 list 方法，新增日期范围筛选 (startDate / endDate)
   * 追溯：LLD 5.3 分页列表 — 日期范围 + 日期倒置校验
   */
  @Get('list')
  @Perms('list')
  @ApiOperation({ summary: '分页/列表查询（含日期范围筛选）' })
  @ApiQuery({ name: 'page', required: false, description: '页码，从 1 开始' })
  @ApiQuery({ name: 'pageSize', required: false, description: '每页条数（1-100）' })
  @ApiQuery({ name: 'keyword', required: false, description: '关键字（模糊匹配配置的字段）' })
  @ApiQuery({ name: 'order', required: false, description: '排序字段，默认 id' })
  @ApiQuery({ name: 'sort', required: false, enum: ['asc', 'desc'], description: '排序方向，默认 desc' })
  @ApiQuery({ name: 'startDate', required: false, description: '开始日期 YYYY-MM-DD' })
  @ApiQuery({ name: 'endDate', required: false, description: '结束日期 YYYY-MM-DD' })
  @ApiPageResult(TransactionRecordVo)
  async list(@Query() query: PageOptions & Record<string, any>) {
    const opts = this.crudOptions.pageQueryOp || {};
    const where: Record<string, any> = {};

    // 关键词模糊匹配（复刻基类 buildWhere 逻辑）
    if (opts.keyWordLikeFields?.length && query.keyword) {
      where.OR = opts.keyWordLikeFields.map((field) => ({
        [field]: { contains: query.keyword },
      }));
    }

    // 字段精确匹配（复刻基类 buildWhere 逻辑）
    if (opts.fieldEq?.length) {
      for (const field of opts.fieldEq) {
        const val = query[field];
        if (val !== undefined && val !== null && val !== '' && typeof val !== 'object') {
          where[field] =
            typeof val === 'string' && /^-?\d+$/.test(val) ? Number(val) : val;
        }
      }
    }

    // 日期范围筛选（LLD 5.3 新增能力）
    if (query.startDate || query.endDate) {
      // 校验日期倒置
      if (query.startDate && query.endDate && query.startDate > query.endDate) {
        return this.fail('开始日期不能晚于结束日期');
      }
      where.transDate = {};
      if (query.startDate) where.transDate.gte = new Date(query.startDate);
      if (query.endDate) {
        // 结束日期包含当天全天
        const end = new Date(query.endDate);
        end.setHours(23, 59, 59, 999);
        where.transDate.lte = end;
      }
    }

    const sort = query.sort === 'asc' || query.sort === 'desc' ? query.sort : undefined;
    const options: PageOptions = {
      page: query.page ? Number(query.page) : undefined,
      pageSize: query.pageSize ? Number(query.pageSize) : undefined,
      order: query.order,
      sort,
    };
    return this.ok(
      await this.service.page(options, where, opts.select, opts.include),
    );
  }

  /**
   * 新增收支记录
   * 重写基类方法以注入 CreateTransactionRecordDto 校验
   * 追溯：SRS 3.5.1 新增 + LLD 5.5
   */
  @Post('add')
  @Perms('add')
  @ApiOperation({ summary: '新增收支记录' })
  @ApiBody({ type: CreateTransactionRecordDto, description: '收支记录创建参数' })
  @ApiResult(TransactionRecordVo)
  async add(@Body() body: CreateTransactionRecordDto) {
    return this.ok(await this.service.add(body));
  }

  /**
   * 更新收支记录
   * 重写基类方法以注入 UpdateTransactionRecordDto 校验
   * 追溯：SRS 3.5.1 编辑 + LLD 5.6
   */
  @Put('update')
  @Perms('update')
  @ApiOperation({ summary: '更新收支记录（body 须含 id）' })
  @ApiBody({ type: UpdateTransactionRecordDto, description: '收支记录更新参数' })
  @ApiResult(TransactionRecordVo)
  async update(@Body() body: UpdateTransactionRecordDto) {
    const { id, ...data } = body;
    return this.ok(await this.service.update(id, data));
  }

  /**
   * 月度汇总统计
   * 按年/月统计收入总额、支出总额和结余
   * 追溯：SRS 3.5.1 汇总统计功能 + LLD 5.9
   */
  @Get('summary')
  @Perms('summary')
  @ApiOperation({ summary: '月度收支汇总（按年/月聚合收入与支出金额）' })
  @ApiQuery({ name: 'year', required: true, description: '统计年份（如 2026）', type: Number })
  @ApiQuery({ name: 'month', required: true, description: '统计月份（1-12）', type: Number })
  @ApiResult(SummaryVo)
  async summary(@Query() query: SummaryQueryDto) {
    const data = await this.transactionRecordService.summary(query.year, query.month);
    return this.ok(data);
  }
}
